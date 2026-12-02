# Exact Raw Archive Reopen

Use only when the user asks to check the original evidence. Prefer an exact locator already available for this question. When only a formal ID or original package key is known, resolve it in the local registered locator index. Only a unique package establishes the locator. For a missing or ambiguous match use the requested study date or known capture/package ID to narrow it; do not choose the newest package by default.

```bash
python3 数学一回滚复习系统/scripts/archive_conversation_package.py \
  --mode locate --repo . --retrieval-key 'KNOWN_EXACT_KEY'
```

Use the returned repository-relative locator_note for the requested read. The Storage Map supports older registered paths. Ordinary tutoring continues with its bounded teaching context.

Verify only:

```bash
python3 数学一回滚复习系统/scripts/archive_conversation_package.py \
  --mode reopen \
  --repo . \
  --locator-note '错题知识网络/wiki/sources/raw_archives/PACKAGE_ID.md' \
  --read-kind verify \
  --archive-root /Volumes/STUDY_ARCHIVE
```

Read the exact conversation when it is necessary:

```bash
python3 数学一回滚复习系统/scripts/archive_conversation_package.py \
  --mode reopen \
  --repo . \
  --locator-note '错题知识网络/wiki/sources/raw_archives/PACKAGE_ID.md' \
  --read-kind conversation \
  --archive-root /Volumes/STUDY_ARCHIVE
```

Select one exact attachment by role and one-based index:

```bash
python3 数学一回滚复习系统/scripts/archive_conversation_package.py \
  --mode reopen \
  --repo . \
  --locator-note '错题知识网络/wiki/sources/raw_archives/PACKAGE_ID.md' \
  --read-kind attachment \
  --attachment-role question_image \
  --attachment-index 1 \
  --archive-root /Volumes/STUDY_ARCHIVE
```

The command rejects the wrong volume, `/Volumes/STUDY_ARCHIVE 1`, unsafe paths, mismatched locator filenames, manifest/package hashes, undeclared files and imprecise attachment selections. It never lists the archive root.

For an image, inspect only the returned exact `archive_path`. For text, use the returned verified text. Preserve answer protection and provenance; archived assistant content is not independent user work.
