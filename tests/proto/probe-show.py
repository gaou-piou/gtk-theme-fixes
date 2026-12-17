import json, sys
for k, v in json.load(sys.stdin).items():
    print(f"{k:22} margin {v['margin']} pad {v['padding']} border {v['border']} min {v['min']}")
