import unittest

from curiousj_framekit import blocks

RC = """\
# >>> curiousj-framekit: top >>>
for _cjf in brew frametop bin; do
    _cjf="$HOME/curiousj-framekit/shell-init/$_cjf.sh"
    [[ -r $_cjf ]] && source "$_cjf"
done
unset _cjf
# <<< curiousj-framekit: top <<<
#
# ~/.bashrc
#
export PATH=~/.local/bin:$PATH
eval "$(mise activate bash)"

# >>> curiousj-framekit: end >>>
for _cjf in waypipe tailscale; do
    _cjf="$HOME/curiousj-framekit/shell-init/$_cjf.sh"
    [[ -r $_cjf ]] && source "$_cjf"
done
unset _cjf
# <<< curiousj-framekit: end <<<
"""


class Remove(unittest.TestCase):
    def test_removes_both_and_tidies_blank_lines(self):
        text = blocks.remove(RC, "top")
        text = blocks.remove(text, "end")
        self.assertEqual(text, "#\n# ~/.bashrc\n#\nexport PATH=~/.local/bin:$PATH\n"
                               'eval "$(mise activate bash)"\n')
        self.assertEqual(blocks.remove(text, "top"), text)

    def test_outside(self):
        self.assertIn("mise activate", blocks.outside(RC))
        self.assertNotIn("_cjf", blocks.outside(RC))


class Ensure(unittest.TestCase):
    def test_add_at_top_then_update_in_place(self):
        text = "export PATH=~/.local/bin:$PATH\n"
        once = blocks.ensure(text, "init", "source ~/x", "top")
        self.assertEqual(once, "# >>> curiousj-framekit: init >>>\nsource ~/x\n"
                               "# <<< curiousj-framekit: init <<<\n\nexport PATH=~/.local/bin:$PATH\n")
        self.assertEqual(blocks.ensure(once, "init", "source ~/x", "top"), once)
        twice = blocks.ensure(once + "more\n", "init", "source ~/y", "top")
        self.assertEqual(twice.count(">>> curiousj-framekit: init >>>"), 1)
        self.assertIn("source ~/y\n", twice)
        self.assertNotIn("source ~/x", twice)
        self.assertTrue(twice.endswith("more\n"))

    def test_add_at_end_and_empty_file(self):
        self.assertEqual(blocks.ensure("", "shims", "case x"),
                         "# >>> curiousj-framekit: shims >>>\ncase x\n# <<< curiousj-framekit: shims <<<\n")
        self.assertEqual(blocks.ensure("a", "shims", "b"),
                         "a\n# >>> curiousj-framekit: shims >>>\nb\n# <<< curiousj-framekit: shims <<<\n")

    def test_block_text(self):
        self.assertTrue(blocks.block(RC, "end").startswith("# >>> curiousj-framekit: end >>>\n"))
        self.assertIsNone(blocks.block(RC, "x"))
