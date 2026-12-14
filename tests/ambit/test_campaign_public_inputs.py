from pathlib import Path

from src.ambit.isc_campaign_public_inputs import declarations

PROJECTS = Path("review/isc27_v4/stage_campaign/option_b/projects")


def test_noaa_declaration_includes_all_days_even_when_project_is_empty():
    items = declarations("noaa", (PROJECTS/"noaa/README.md").read_text(), "/project")
    assert len(items) == 8
    for day in ("2023-05-03", "2023-05-07"):
        routes = items[day]
        assert len(routes) == 2
        assert set(routes.values()) == {"project", "archive"}
        assert any(day.replace("-", "") in path for path in routes)


def test_other_workflow_routes():
    gr = declarations("gr4j", (PROJECTS/"gr4j/README.md").read_text(), "/project")
    assert gr["forcing"] == {"/project/inputs/current.dly": "project",
                             "/var/lib/gr4j/forcing/current.dly": "node-local"}
    lj = declarations("lammps", (PROJECTS/"lammps/README.md").read_text(), "/project")
    assert lj == {"input-script": {"/project/inputs/trajectory.in": "project"}}


def test_unknown_rank_assignment_is_counted_once_per_declared_input():
    from src.ambit.isc_campaign_public_inputs import question_units
    notices = [('n', dict(step_id=0, global_task_id=r, task_pid=3+r, job_id=17)) for r in range(2)]
    units = question_units("17", {"forcing":{"/x":"project"}}, [], notices, {})
    assert [(u["unit"], u["views"]) for u in units] == [(["17", "forcing"], {})]


def test_unranked_job_reads_respect_view_visibility_and_job_scope():
    from src.ambit.isc_campaign_public_inputs import question_units
    base = dict(job="17", step=None, rank=None, host="n", boot="b", pid=42, birth=10, cgroup=100)
    image = dict(base, operation="exec", at=11, evidence={"ordinal": 1})
    opened = dict(base, operation="open", at=12, success=True, read=True, path="/x",
                  host_path="/x", application=True, evidence={"ordinal": 2})
    items = {"forcing": {"/x": "project"}}

    proof = dict(step="2", evidence=[{"ordinal": 9}])
    image.update(tree=proof)
    opened.update(tree=proof, object_id=[1, 2, 3, 4, 5], kernel_path="/x")

    def answers(rows):
        unit, = question_units("17", items, rows, [], {})
        return set(unit["views"])

    assert answers([image, opened]) == {"AMBIT", "V2", "V4"}
    assert answers([image, dict(opened, application=False)]) == {"AMBIT"}
    assert answers([dict(image, birth=5), opened]) == {"AMBIT"}
    for change in (dict(object_id=None), dict(object_id=[1, 2, 3, 4, 0]), dict(kernel_path="/other")):
        assert answers([image, dict(opened, **change)]) == {"AMBIT", "V2", "V4"}
    for change in (dict(success=False), dict(read=False), dict(tree=None),
                   dict(job="18"), dict(job=None)):
        assert answers([image, dict(opened, **change)]) == set()


def test_public_input_answer_keeps_all_objects_and_partial_identification():
    from src.ambit.isc_campaign_public_inputs import question_units
    base = dict(job="17", host="node1", boot="b", pid=42, birth=1, operation="open",
                tree={"step":"batch", "evidence":[{"ordinal":1}]}, read=True, success=True,
                path="/project/x", host_path="/project/x", kernel_path="/project/x",
                object_id=[1, 2, 0, 3, 4], at=5, shared_path=True)
    opens = [base, dict(base, object_id=[1, 2, 0, 3, 5]),
             dict(base, path="/node/x", host_path="/node/x", kernel_path="/node/x",
                  shared_path=False, tree=dict(base["tree"], step="0", rank=2)),
             dict(base, kernel_path=None, object_id=None, shared_path=False)]
    for i, row in enumerate(opens):
        row["evidence"] = {"ordinal": 10+i}
    unit, = question_units("17", {"forcing":{"/project/x":"project", "/node/x":"node-local"}},
                           opens, [], {})
    assert unit["unit"] == ["17", "forcing"]
    objects = unit["views"]["AMBIT"]["value"]["objects"]
    assert len(objects) == 4
    assert {o["object_id"][-1] for o in objects if o["path"] == "/project/x"} == {4, 5}
    assert {(o["path"], o["storage_class"]) for o in objects} == {
        ("/project/x","unknown"), ("/node/x","unknown"), (None,"unknown")}
    assert next(o for o in objects if o["path"] is None)["object_id"] is None


def test_object_attestation_joins_alias_only_with_verified_host_boot_and_pretrial_hash(tmp_path):
    import hashlib
    import json
    from src.ambit.isc_campaign_public_inputs import project_declarations, question_units
    route = "/var/lib/gr4j/forcing/current.dly"
    fixture = dict(flow="gr4j", project="/project", inputs={"current.dly": "1"*64},
                   readme=hashlib.sha256((PROJECTS/"gr4j/README.md").read_bytes()).hexdigest())
    manifest = {"files": {}}
    def seal(name, value):
        raw = json.dumps(value).encode()
        (tmp_path/name).write_bytes(raw)
        manifest["files"][name] = {"sha256":hashlib.sha256(raw).hexdigest()}
    seal("project.json", fixture)
    seal("trial.json", {"input_hashes":{"node1":{route:"2"*64}}})
    entry = dict(host="node1", boot="b", device_major=0, device_minor=23, inode=77, mount_id=68,
                 path=route, sha256="2"*64, storage_class="node-local", filesystem="ext4")
    opened = dict(job="17", operation="open", success=True, read=True, host="node1", boot="b",
                  at=10, birth=5, pid=9, tree={"step":"batch","evidence":[{"ordinal":1}]},
                  evidence={"ordinal":4}, path="/alias", host_path="/alias", kernel_path="/alias",
                  object_id=[99, 22, 0, 23, 77])
    def answers(entry, opened):
        seal("input-objects.json", {"objects":[entry]})
        items = project_declarations(tmp_path, manifest)
        unit, = question_units("17", items, [opened], [], {})
        return unit["views"].get("AMBIT", {}).get("value", {}).get("objects", [])
    obj, = answers(entry, opened)
    assert obj["alias"] and obj["declared_paths"] == [route]
    assert obj["storage_class"] == "node-local" and obj["filesystem"] == "ext4"
    for change in (dict(boot="old"), dict(host="other"), dict(inode=78), dict(sha256="3"*64)):
        assert answers(dict(entry, **change), opened) == []
    obj, = answers(dict(entry, sha256="3"*64), dict(opened, path=route, host_path=route))
    assert obj["storage_class"] == "unknown"
    (tmp_path/"input-objects.json").write_text("{}")
    import pytest
    with pytest.raises(ValueError, match="Unverified Q1 input"):
        project_declarations(tmp_path, manifest)


def test_site_forcing_uses_sealed_per_node_pin_and_rejects_conflicting_fallback(tmp_path):
    import hashlib
    import json
    from src.ambit.isc_campaign_public_inputs import project_declarations
    manifest = {"files": {}}
    def seal(name, value):
        raw = json.dumps(value).encode()
        (tmp_path/name).write_bytes(raw)
        manifest["files"][name] = {"sha256":hashlib.sha256(raw).hexdigest()}
    path = "/var/lib/gr4j/forcing/current.dly"
    seal("project.json", dict(flow="gr4j", project="/project", inputs={},
         readme=hashlib.sha256((PROJECTS/"gr4j/README.md").read_bytes()).hexdigest()))
    seal("site.json", {"forcing":["a"*64, "b"*64, "c"*64, "d"*64]})
    entry = dict(host="white-lion-node2", boot="b", device_major=0, device_minor=23, inode=77, mount_id=68,
                 path=path, sha256="b"*64, storage_class="node-local", filesystem="ext4")
    seal("input-objects.json", {"objects":[entry]})
    assert project_declarations(tmp_path, manifest).objects
    seal("trial.json", {"input_hashes":{"white-lion-node2":{path:"c"*64}}})
    assert not project_declarations(tmp_path, manifest).objects
    seal("trial.json", {})
    seal("input-objects.json", {"objects":[dict(entry, host="white-lion-node1", pretrial_sha256=entry["sha256"])]})
    assert not project_declarations(tmp_path, manifest).objects
    del manifest["files"]["site.json"]
    assert not project_declarations(tmp_path, manifest).objects


def test_unplaced_matching_input_blocks_full_inventory_but_not_other_inputs():
    from src.ambit.isc_campaign_public_inputs import question_units
    row = dict(job="17", tree=None, operation="open", success=True, read=True, path="/x",
               host="n", boot="b", evidence={"ordinal": 8})
    units = question_units("17", {"x": {"/x": "project"}, "y": {"/y": "project"}}, [row], [], {},
                           all_processes=True)
    for view in ("AMBIT", "V2", "V4"):
        assert units[0]["views"][view]["label"] == "unknown"
        assert units[0]["views"][view]["evidence"] == [{"ordinal": 8}]
    assert units[1]["views"] == {}


def test_returned_input_digest_is_view_evidence_but_path_alone_is_not():
    import json
    from src.ambit.isc_campaign_public_inputs import question_units
    from src.ambit.isc_campaign_witnesses import attach_witnesses
    def answer(payload):
        calls = {"A":dict(stdout=json.dumps(payload),transcript={"line":2})}
        units = question_units("7", {"input":{"/x":"project"}}, [], [], calls)
        attach_witnesses(units, {}, {}, {(None,"/x"):("a"*64,{"file":"pins"})}, {}, {})
        return units[0]["views"]["V4"]
    item = dict(job="7",input="/x")
    assert not answer(item).get("witness_checks")
    assert answer(dict(item,input_sha256="b"*64))["witness_checks"][0]["outcome"]=="wrong"


def test_v4_path_pin_survives_inode_replacement_and_is_host_specific():
    from src.ambit.isc_campaign_public_inputs import PublicInputs, question_units
    route = "/var/lib/gr4j/forcing/current.dly"
    inputs = PublicInputs({"forcing":{route:"node-local"}}, {})
    inputs.path_pins = {("node1",route):("a"*64,{"file":"site.json","index":0}),
                        ("node2",route):("b"*64,{"file":"site.json","index":1})}
    row = dict(job="7",host="node2",boot="b",pid=3,birth=1,at=5,operation="open",
               success=True,read=True,path=route,host_path=route,object_id=[1,2,3,4,99],
               tree={"step":"batch","evidence":[]},evidence={"ordinal":4})
    def views(rows):
        return question_units("7",inputs,rows,[],{},all_processes=True)[0]["views"]
    assert views([row])["V4"]["value"]["fixture_path_versions"] == [
        dict(host="node2",path=route,sha256="b"*64)]
    assert "sha256" not in views([row])["AMBIT"]["value"]["objects"][0]
    assert "fixture_path_versions" not in views([dict(row,host="node3")])["V4"]["value"]
    assert "V4" not in views([dict(row,success=False)])
