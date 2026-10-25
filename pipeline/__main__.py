"""The whole pipeline in one command: python -m pipeline
Downloads (or reuses today's cache), builds data/processed/panel_monthly.csv, writes data/quality_report.md."""
from pipeline.extract import fred, mfapi, mospi, repo_rate
from pipeline.transform.build import main

for mod in (fred, mfapi, mospi, repo_rate):
    print(mod.__name__)
    mod.main()
main()
