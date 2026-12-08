"""Allow the P3b open loop to use a private NFS or local fixture directory."""
from pathlib import Path
import sys
from generate import replace

source, output = map(Path, sys.argv[1:])
text = replace(source.read_text(), '    char directory[] = "/tmp/ambit-p0-open-XXXXXX";',
               '''    const char *root = getenv("AMBIT_NFS_BENCH_ROOT");
    char directory[4096];
    require(root != NULL, "fixture parent");
    int n = snprintf(directory, sizeof(directory), "%s/ambit-p0-open-XXXXXX", root);
    require(n > 0 && (size_t)n < sizeof(directory), "fixture path");
''')
output.write_text(text)
