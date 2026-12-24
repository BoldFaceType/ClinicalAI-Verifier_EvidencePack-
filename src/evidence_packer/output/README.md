# Appeal PDF golden history

NON-162 paginated logical lines at 50 rows per Letter page. Its original
one-page SHA-256 was `4fa73789f222ebd92a53c58fe89666981cd5b4e81cccb9821c371b6778bd5bd5`.

NON-171 intentionally changes even short PDFs to Courier with WinAnsi encoding.
The same 48-entry fixture now hashes to
`34b2e1f39e212cb50580d83d69741c73a1425fe347edb55e8ac5562f094a67a8`.
At 12 pt, 64 characters occupy 460.8 of the available 468 points. Words
wrap before pagination, and long tokens continue without added hyphens.
The baseline, leading and 50-row limit are unchanged.

The PDF represents ≥, ≤ and ≠ as >=, <= and !=. Whitespace becomes spaces.
Unsupported characters appear as code points such as [U+6F22].
Use packet.json for the original text. With Poppler installed, the pagination
tests also compare extracted words and their bounding boxes to the expected
text and printable area.
