import unittest

from syntax_rope import (
    IDENTITY_SUMMARY,
    IN_BLOCK_COMMENT,
    IN_LINE_COMMENT,
    IN_STRING,
    NORMAL,
    RopeBuffer,
    compose,
    linear_scan,
    summarize_chunk,
)


SAMPLE_CODE = (
    'int main() {\n'
    '  const char *msg = "hello (world) \\"escaped\\""; // ignore )\n'
    '  /* block (comment\n'
    '     spanning lines) */ return foo(bar[0]);\n'
    '}\n'
)


class Step1SummarizeChunk(unittest.TestCase):
    def test_strings_and_comments_ignored_for_parens(self):
        s = summarize_chunk(SAMPLE_CODE)
        t = s.transitions[NORMAL]
        self.assertEqual(t.exit_state, NORMAL)
        self.assertEqual(t.delta, 0)
        self.assertEqual(t.min_delta, 0)

    def test_entry_inside_block_comment_respects_closing_delimiter(self):
        s = summarize_chunk("still comment ) */ (real")
        t = s.transitions[IN_BLOCK_COMMENT]
        self.assertEqual(t.exit_state, NORMAL)
        self.assertEqual(t.delta, 1)


class Step2MonoidCompose(unittest.TestCase):
    def test_associativity_across_split_tokens(self):
        a = summarize_chunk('fn(a, "hi /')
        b = summarize_chunk('* still str */") + /')
        c = summarize_chunk('* comment ) */ )')
        self.assertEqual(compose(compose(a, b), c), compose(a, compose(b, c)))

    def test_identity_and_min_delta_dip(self):
        s1 = summarize_chunk("))((")
        self.assertEqual(compose(IDENTITY_SUMMARY, s1), s1)
        self.assertEqual(compose(s1, IDENTITY_SUMMARY), s1)
        self.assertEqual(s1.transitions[NORMAL].delta, 0)
        self.assertEqual(s1.transitions[NORMAL].min_delta, -2)


class Step3RopeBuildAndQuery(unittest.TestCase):
    def test_query_matches_linear_scan_at_every_offset(self):
        buf = RopeBuffer.from_text(SAMPLE_CODE, chunk_size=7)
        self.assertEqual(buf.to_text(), SAMPLE_CODE)
        for off in range(len(SAMPLE_CODE) + 1):
            self.assertEqual(
                buf.query_at(off),
                linear_scan(SAMPLE_CODE[:off]),
                f"mismatch at offset {off}",
            )


class Step4PersistentEdits(unittest.TestCase):
    def test_insert_block_comment_splits_chunk_and_preserves_old_snapshot(self):
        v1 = RopeBuffer.from_text("fn a() { return (1 + 2); }\n", chunk_size=5)
        # Insert an unclosed '/*' across an arbitrary spot; v1 must remain intact.
        v2 = v1.replace(5, 5, "/* ")
        self.assertEqual(v1.to_text(), "fn a() { return (1 + 2); }\n")
        self.assertEqual(v2.to_text(), "fn a(/* ) { return (1 + 2); }\n")
        self.assertEqual(v2.query_at(v2.length), (IN_BLOCK_COMMENT, 1))
        self.assertEqual(v1.query_at(v1.length), (NORMAL, 0))

        # Close the block comment later and verify every offset matches linear_scan
        v3 = v2.replace(19, 19, " */ ")
        full = v3.to_text()
        for off in range(0, len(full) + 1, 3):
            self.assertEqual(v3.query_at(off), linear_scan(full[:off]))

    def test_string_and_line_comment_entry_states(self):
        buf = RopeBuffer.from_text('"unclosed\n// line\n(x)', chunk_size=4)
        self.assertEqual(buf.query_at(9), (IN_STRING, 0))
        buf2 = buf.replace(9, 9, '"')
        self.assertEqual(buf2.query_at(buf2.length), (NORMAL, 0))
        self.assertEqual(buf2.query_at(13), (IN_LINE_COMMENT, 0))


class Step5UnmatchedAndLogarithmicBounds(unittest.TestCase):
    def test_has_unmatched_close_in_o1(self):
        ok = RopeBuffer.from_text("(a (b) c)", chunk_size=3)
        bad = RopeBuffer.from_text("(a )) (b)", chunk_size=3)
        self.assertFalse(ok.has_unmatched_close())
        self.assertTrue(bad.has_unmatched_close())

    def test_logarithmic_query_hops_on_large_buffer(self):
        line = "void f(int x) { /* c */ return (x + 1); }\n"
        big = line * 1500  # ~63 KB -> ~2,000 leaves at chunk_size=32
        buf = RopeBuffer.from_text(big, chunk_size=32)
        edited = buf.replace(100, 100, "/* comment ")
        state, depth = edited.query_at(edited.length - 5)
        self.assertEqual((state, depth), linear_scan(edited.to_text()[: edited.length - 5]))
        self.assertLessEqual(edited.last_query_visits, 25)


if __name__ == "__main__":
    unittest.main()
