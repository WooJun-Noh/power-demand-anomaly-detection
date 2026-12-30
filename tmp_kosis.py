import json
from analyst.sources.base import service_key
from facts.openapi import KOSIS, http_get
from part5_money.realty_fetch import scrub
key = service_key()
for n in [955, 956, 957, 958, 959, 960, 961, 963, 964, 965, 969, 970, 971, 972, 973, 975, 976, 977, 978, 979, 981, 982, 983, 984, 985, 986, 987, 988, 989, 990]:
    try:
        d = json.loads(http_get(KOSIS, {"serviceKey": key, "format": "json", "STAT_JIPYO_ID": n, "RN": 0, "SRV_RN": 2, "pageNo": 1, "numOfRows": 40}))["response"]
        items = d["body"]["items"]["item"]
        print(n, {k: v for k, v in items[0].items() if k not in ("val",)}, [(i["itmNm"], i["prdDe"], i["val"]) for i in items[-4:]], flush=True)
    except Exception as e:  # noqa: BLE001
        print(scrub(f"{n} {type(e).__name__} {e}"[:200], key), flush=True)
