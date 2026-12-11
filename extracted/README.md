# VID question bank – extracted

Source: `VID.pdf` (64 pages). `VID (1).pdf` is an identical copy and was skipped.

## Files
- `questions.json`: all 400 questions in a form the app can load directly
- `images/`: 145 pictures, one per question that has one, named by question id (e.g. `q001.png`)
- `VID_questions_review.xlsx`: the same questions with picture thumbnails, for checking by hand
- `scripts/`: the extraction script, so it can be re-run (`python3 parse.py VID.pdf out`)

## Format of each question in questions.json
```json
{
  "id": "q001",
  "test_number": 1,
  "topic": "right_of_way",
  "question": "Which car has the right of way?",
  "image": "images/q001.png",
  "options": ["Car C", "Car B", "Car A"],
  "answer_index": 1,
  "answer_letter": "B",
  "answer": "Car B",
  "source": {"file": "VID.pdf", "pages": [1], "bold_answer_index": 1},
  "needs_review": false,
  "review_notes": []
}
```
- `test_number`: the PDF has 16 tests of 25 questions (tests 1–10 and 21–26).
- `topic`: a rough guess from keywords. Check it before using it for practice by topic.
- `answer_index`: taken from the "Y" in the CORRECT ANSWER column. The PDF also shows the right answer in bold. Where the two don't match, `bold_answer_index` shows the bold choice and the question is flagged.

## Known problems to check (11 questions flagged)
- In 6 questions the "Y" and the bold answer don't match: q102, q190, q195, q234, q257, q287
- q101: the picture is broken in the PDF itself and there is no usable diagram
- q102: the options mention Car A, but the picture only shows cars B and C
- q258: only 2 options in the PDF
- q262, q394: 4 options in the PDF instead of 3
- q396: two options have the same text

## Duplicates
Some questions repeat across tests: about 287 different wordings in 400 rows. If you use the full bank for random practice, remove the duplicates.
