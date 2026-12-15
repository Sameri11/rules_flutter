#!/usr/bin/env python3
"""Summarize a Bazel --experimental_remote_grpc_log without exposing the instance name.

Usage: grpc_log_summary.py GEN_DIR GRPC_LOG [JSON_OUT]
GEN_DIR holds Python modules generated from remote_execution_log.proto and its imports.
"""

import collections
import json
import re
import sys

sys.path.insert(0, sys.argv[1])

from google.protobuf.internal.decoder import _DecodeVarint32  # noqa: E402
from google.rpc import code_pb2  # noqa: E402

import remote_execution_log_pb2 as log_pb2  # noqa: E402


def code_name(status):
    try:
        return code_pb2.Code.Name(status.code)
    except ValueError:
        return str(status.code)


def entries(path):
    data = open(path, "rb").read()
    pos = 0
    while pos < len(data):
        size, pos = _DecodeVarint32(data, pos)
        entry = log_pb2.LogEntry()
        entry.ParseFromString(data[pos : pos + size])
        pos += size
        yield entry


def blob(resource):
    # Drops the instance name and upload UUID: keeps `<hash>/<size>`.
    match = re.search(r"blobs/(?:[a-z0-9]+/)?([0-9a-f]{64})/(\d+)", resource)
    return f"{match.group(1)[:16]}/{match.group(2)}" if match else "?"


def short(digest):
    return f"{digest.hash[:16]}/{digest.size_bytes}"


def outputs(result):
    return {
        "exit_code": result.exit_code,
        "files": [[f.path, short(f.digest)] for f in result.output_files],
        "directories": [[d.path, short(d.tree_digest)] for d in result.output_directories],
        "symlinks": [[s.path, s.target] for s in list(result.output_symlinks) + list(result.output_file_symlinks) + list(result.output_directory_symlinks)],
        "stdout": short(result.stdout_digest) if result.HasField("stdout_digest") else None,
        "stderr": short(result.stderr_digest) if result.HasField("stderr_digest") else None,
    }


def main():
    methods = collections.Counter()
    actions = collections.defaultdict(lambda: {"get": [], "update": []})
    missing = []
    writes = []
    reads = []
    for entry in entries(sys.argv[2]):
        method = entry.method_name.rsplit("/", 1)[-1]
        status = code_name(entry.status)
        methods[(method, status)] += 1
        meta = entry.metadata
        who = f"{meta.action_mnemonic} {meta.target_id}".strip()
        details = entry.details
        kind = details.WhichOneof("details")
        if kind == "get_action_result":
            req = details.get_action_result.request
            record = {"status": status, "message": entry.status.message[:300]}
            if status == "OK":
                record["result"] = outputs(details.get_action_result.response)
            actions[(short(req.action_digest), who)]["get"].append(record)
        elif kind == "update_action_result":
            req = details.update_action_result.request
            actions[(short(req.action_digest), who)]["update"].append(
                {"status": status, "message": entry.status.message[:300], "result": outputs(req.action_result)}
            )
        elif kind == "find_missing_blobs":
            fmb = details.find_missing_blobs
            missing.append(
                {
                    "who": who,
                    "status": status,
                    "requested": len(fmb.request.blob_digests),
                    "missing": [short(d) for d in fmb.response.missing_blob_digests],
                }
            )
        elif kind == "write":
            w = details.write
            writes.append(
                {
                    "who": who,
                    "status": status,
                    "message": entry.status.message[:300],
                    "blobs": sorted({blob(r) for r in w.resource_names}),
                    "committed": w.response.committed_size,
                    "bytes_sent": w.bytes_sent,
                }
            )
        elif kind == "read":
            r = details.read
            reads.append(
                {"who": who, "status": status, "message": entry.status.message[:300], "blob": blob(r.request.resource_name), "bytes": r.bytes_read}
            )
    summary = {
        "methods": {f"{m} {s}": n for (m, s), n in sorted(methods.items())},
        "actions": [
            {"action": digest, "who": who, **calls}
            for (digest, who), calls in sorted(actions.items(), key=lambda item: item[0][1])
        ],
        "find_missing_blobs": missing,
        "writes": writes,
        "reads": reads,
    }
    print("== gRPC calls by method and status")
    for key, n in summary["methods"].items():
        print(f"  {n:6d}  {key}")
    print("== GetActionResult status by mnemonic")
    by_mnemonic = collections.Counter()
    for a in summary["actions"]:
        for g in a["get"]:
            by_mnemonic[(a["who"].split(" ")[0], g["status"])] += 1
    for (mnemonic, status), n in sorted(by_mnemonic.items()):
        print(f"  {n:6d}  {status:10s} {mnemonic}")
    print("== Action cache calls per action")
    for a in summary["actions"][:60]:
        gets = ",".join(g["status"] for g in a["get"]) or "-"
        updates = ",".join(u["status"] for u in a["update"]) or "-"
        print(f"  {a['action']}  get={gets}  update={updates}  {a['who']}")
        for u in a["update"]:
            if u["status"] != "OK":
                print(f"      update error: {u['message']}")
    print("== FindMissingBlobs")
    for f in missing[:60]:
        print(f"  {f['status']} requested={f['requested']} missing={len(f['missing'])} {f['who']}")
    print("== ByteStream Write")
    for w in writes[:60]:
        print(f"  {w['status']} sent={w['bytes_sent']} committed={w['committed']} blobs={w['blobs']} {w['who']} {w['message']}")
    print("== ByteStream Read (non-OK only)")
    for r in [r for r in reads if r["status"] != "OK"][:60]:
        print(f"  {r['status']} {r['blob']} {r['who']} {r['message']}")
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w") as out:
            json.dump(summary, out, indent=1)


if __name__ == "__main__":
    main()
