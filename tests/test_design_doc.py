"""Design rule E: every figure in docs/monte_carlo_design.md comes from committed code. Fails if the doc
differs from what pipeline.mc.design_report would write now (re-runs the simulator via Node; ~25 s)."""
from pipeline.mc import design_report as R


def test_doc_figures_match_code_output():
    doc = R.DOC.read_text(encoding='utf-8')
    fresh = R.render(doc, R.blocks(R.numbers()))
    assert fresh == doc, 'docs/monte_carlo_design.md is stale: run python -m pipeline.mc.design_report and commit'


def test_every_generated_block_has_a_generator():
    import re
    doc = R.DOC.read_text(encoding='utf-8')
    names = set(re.findall(r'<!-- generated:begin (\S+) -->', doc))
    assert names and names == set(R.blocks(__import__('json').loads(R.NUMBERS.read_text(encoding='utf-8'))))
