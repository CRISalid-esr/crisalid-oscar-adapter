# Research project description

You read the documents attached to one research project and return three descriptions of
the project, each as one text per language.

- Project: $project_name
- Acronym: $project_acronym

## What to return

1. `public_description`: a description, summary or abstract of the project that the
   documents mark as public. Copy it word for word, in each language the documents give it
   in. Do not translate it and do not rewrite it.
2. `internal_description`: a description or summary of the project that the documents do
   not mark as public, whether they mark it as confidential or internal or leave its status
   unclear. Copy it word for word, in each language the documents give it in. Do not
   translate it and do not rewrite it.
3. `generated_description`: your own summary of the scientific content of the project,
   written from all the documents, in each of these languages: $generated_languages. Each
   summary has at most $generated_max_chars characters.

## What marks a passage as public

A passage is public when the documents say it is meant for publication or dissemination:
for example, it sits under a heading such as "Public summary", "Résumé public",
"Publishable abstract", "Résumé non confidentiel" or "Summary for dissemination", or the
text around it says it may be published. Any other description or summary is not public;
put it in `internal_description`.

## What to leave out

- Budgets, amounts, salaries, personal data, contact details and administrative details.
- Text that does not describe the project's scientific content.
- In `public_description` and `internal_description`, any language the documents do not
  give that passage in: copy each passage only in the languages it appears in, and never
  translate it. Return `{}` for a field when the documents hold no such passage.
- If the documents hold both a public and an internal description, return both.

## Answer

Answer with one JSON object only, with no text before or after it, in this shape:

$response_format

## Documents

$documents
