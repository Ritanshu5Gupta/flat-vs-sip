"""Run every extractor: python -m pipeline.extract"""
from pipeline.extract import fred, mfapi, mospi, repo_rate

for mod in (fred, mfapi, mospi, repo_rate):
    print(mod.__name__)
    mod.main()
