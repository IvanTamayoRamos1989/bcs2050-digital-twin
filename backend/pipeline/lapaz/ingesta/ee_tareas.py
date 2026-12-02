import sys, ee
ee.Initialize(project="bcs2050")
ops = [o for o in ee.data.listOperations()
       if o.get("metadata", {}).get("description") == "ob_temporal_2023_lapaz"]
ops.sort(key=lambda o: o["metadata"].get("createTime", ""), reverse=True)
if sys.argv[1] == "cancelar":
    activas = [o for o in ops if o["metadata"].get("state") in ("PENDING", "RUNNING")]
    for o in activas:
        ee.data.cancelOperation(o["name"]); print("Cancelada:", o["name"])
    if not activas: print("Sin tareas activas")
else:
    print(ops[0]["metadata"].get("state") if ops else "NINGUNA")
