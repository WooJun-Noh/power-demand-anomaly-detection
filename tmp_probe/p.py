import base64, gzip, pathlib
from facts import figures
figures.main(["--out","f.json"])
print("B64"+base64.b64encode(gzip.compress(pathlib.Path("f.json").read_bytes(),9)).decode())
