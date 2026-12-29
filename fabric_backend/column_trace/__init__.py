"""COLLIN1 (29 December 2026): from SQL files and notebooks to a column mapping, source to target, level by level.

    read.py     files -> units (a file, a procedure, a notebook) -> statements, each with its file and line
    engine.py   statements -> what each column is made of, by rules; what the rules cannot settle is said, not guessed
    frames.py   the plain, statically readable PySpark DataFrame forms, into the same model
    answer.py   the answer: trace() -> one JSON document, and the same as text
    xlsx.py     the mapping as an .xlsx file, written with the standard library
    page.py     the page /trace, its switch KRUSGRAPH_COLUMN_LINEAGE (off by default) and what its worker loads

Nothing here runs the code it reads, opens a connection or writes a file. The SQL parser is sqlglot (MIT), used for
parsing only: its own lineage module answers without saying when it is unsure, so the columns are resolved here. sqlglot
is not a dependency of this package: the page loads the unmodified wheel in static/trace/, and only that page does.
"""
