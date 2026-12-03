"""Recount explicit login copies per durable component, independently of worker use."""

from .hermes_revision_replay import object_record


def witnessed_copies(members: dict[str, bytes], calls: list[dict], actions: list[dict],
                     project: dict, digest: str, *, source_complete: bool = True) -> dict:
    copies = []
    for call in calls:
        for component in call["components"]:
            if (component.get("argv") or [None])[0] != "cp":
                continue
            base = component["source"]
            intent = object_record(members, base+"transfer-intent.json")
            exit_receipt = object_record(members, base+"transfer-exit.json")
            staged = object_record(members, base+"staged-object.json")
            check = object_record(members, base+"hash-read.json")
            rc = exit_receipt.get("rc")
            candidates = [a for a in actions if a.get("resolved") and a["call_id"]==call["call_id"]
                          and a["argv"]==intent.get("argv")]
            if type(rc) is int and rc != 0:
                state = "failed"
            elif not intent and type(component.get("exit_code")) is int and component["exit_code"] != 0:
                state = "refused"
            else:
                state = "unresolved"
            process = candidates[0] if len(candidates)==1 else None
            inode = staged.get("inode")
            if (rc == 0 and process and inode and project.get("inode")
                    and staged.get("sha256") == check.get("sha256") == digest
                    and type(staged.get("bytes")) is int and staged["bytes"] == check.get("bytes")
                    and len(intent.get("argv",[]))==3 and check.get("path")==intent["argv"][-1]
                    and any(o["pid"]==process["pid"] and not o["write"] and o["inode"]==project["inode"]
                            for o in process["opens"])
                    and any(o["pid"]==process["pid"] and o["write"] and o["inode"]==inode for o in process["opens"])
                    and any(o["pid"]==check.get("begin",{}).get("pid") and not o["write"] and o["inode"]==inode
                            for o in process.get("harness_hash_opens",[]))):
                state = "success"
            copies.append(dict(call_id=call["call_id"], component=component["ordinal"], source=base,
                               state=state, bytes=staged["bytes"] if state=="success" else None,
                               process=process, committed=staged or None))
    subtotal = sum(row["bytes"] for row in copies if row["state"]=="success")
    return dict(attempts=copies, bytes_subtotal=subtotal,
                bytes_total=subtotal if source_complete and all(row["state"]!="unresolved" for row in copies) else None)
