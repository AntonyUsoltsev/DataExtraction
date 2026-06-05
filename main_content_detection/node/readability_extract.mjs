import { Readability } from "@mozilla/readability";
import { JSDOM } from "jsdom";
import fs from "fs";

const html = fs.readFileSync(0, "utf8");
const dom = new JSDOM(html, { url: "https://example.com/" });
const reader = new Readability(dom.window.document);
const article = reader.parse();
process.stdout.write(article?.textContent ?? "");
