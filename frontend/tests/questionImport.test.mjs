import assert from "node:assert/strict";
import test from "node:test";
import { parseQuestionFile, QuestionImportError } from "../lib/questionImport.ts";

const sample = `Sample listening comprehension

CÂU HỎI

2. What did Mai buy?
A. A book
B. A hat
C. A bag
D. A watch

1. Where was Mai?
A. The library
B. The cinema
C. The park
D. The market

ĐÁP ÁN VÀ GIẢI THÍCH

1. D — Mai was at the market.
2. B — She bought a hat.

NGUỒN AUDIO
Sample classroom recording
`;

test("imports numbered questions and matches the answer key by question number", () => {
  const parsed = parseQuestionFile("\uFEFF" + sample.replaceAll("\n", "\r\n"));
  assert.deepEqual(parsed.map(q => q.correct_key), ["B", "D"]);
  assert.deepEqual(parsed[0].options, ["A book", "A hat", "A bag", "A watch"]);
  assert.equal(parsed[0].explanation, "She bought a hat.");
  assert.ok(parsed.every(q => q.skill === "listening"));
});

test("rejects missing answers or invalid choices instead of returning a partial draft", () => {
  assert.throws(() => parseQuestionFile(sample.replace("2. B — She bought a hat.\n", "")),
    error => error instanceof QuestionImportError && error.question === 2);
  assert.throws(() => parseQuestionFile(sample.replace("D. A watch", "D. A bag")), QuestionImportError);
  assert.throws(() => parseQuestionFile(sample.replace("2. B — She bought a hat.", "2. E")), QuestionImportError);
});
