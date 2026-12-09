"""Ошибки SDK: понятная диагностика без повторных запросов и вывода тела ответа."""
import unittest
from unittest.mock import Mock, patch

from openai import APIStatusError, APIConnectionError
from ontology_population.extraction.routerai_client import RouterAIClient


class RouterAIClientTests(unittest.TestCase):
    def request_failure(self, error):
        with patch.dict('os.environ', {'ROUTERAI_API_KEY': 'test-secret'}), patch(
                'ontology_population.extraction.routerai_client.OpenAI') as sdk:
            create = sdk.return_value.__enter__.return_value.chat.completions.create
            create.side_effect = error
            with self.assertRaises(ValueError) as caught:
                RouterAIClient('example/model').extract({'blocks': []})
            create.assert_called_once()
            self.assertEqual(sdk.call_args.kwargs['max_retries'], 0)
            self.assertIsNone(caught.exception.__cause__)
            return str(caught.exception)

    def test_http_errors_explain_status_without_echoing_body(self):
        for status, hint in [(400, 'JSON'), (401, 'Ключ'), (402, 'средств'),
                             (403, 'Доступ'), (404, 'не найдены'), (429, 'лимит'),
                             (500, 'Сбой'), (503, 'каталоге')]:
            with self.subTest(status=status):
                error = APIStatusError('test-secret', response=Mock(status_code=status),
                                       body={'error': 'test-secret and source document'})
                message = self.request_failure(error)
                self.assertIn(f'HTTP {status}', message)
                self.assertIn('example/model', message)
                self.assertIn(hint, message)
                self.assertNotIn('test-secret', message)
                self.assertNotIn('source document', message)

    def test_connection_error_does_not_retry(self):
        message = self.request_failure(APIConnectionError(request=Mock()))
        self.assertIn('соединения', message)
        self.assertIn('автоматического повтора нет', message)
