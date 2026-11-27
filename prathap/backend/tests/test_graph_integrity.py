import subprocess,sys
def test_bundled_graph_checksums_match_manifest():
    assert subprocess.run([sys.executable,'scripts/verify_datasets.py'],cwd='.',capture_output=True).returncode==0
