# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2024-2026 SuperNovae Studio <contact@supernovae.studio>
"""Closed assertions on journaled harness-image receipts, never a blob/file oracle.

The native verifier still owns the chain verdict. This reader inspects the same
frozen bytes, like the prologue assertions; it never opens a reported path or CAS
locator. A stored receipt is evidence of the observed store answer, not proof
that the blob remains available, is an image, or was produced by a named model.
"""
import re

SOURCE = {"session_config", "confirmed_selection", "accepted_request", "unspecified"}
IMAGE_KEYS = {"schema", "source", "tool_call_id", "mime_type", "received_bytes", "blob",
              "storage", "storage_failure", "received_sha256", "reported_saved_path",
              "file_verified", "permission_evidence"}
# An image the engine took from the seat's session folder (17 §Harness image observations).
FOLDER_KEYS = {"seat", "folder_entry", "file_mtime_ms", "request_tool_call_id"}
FOLDER_SEATS = {"antigravity"}
FOLDER_TYPES = {"image/png", "image/jpeg", "image/webp"}
FOLDER_MAX_BYTES = 6 * 1024 * 1024
# The id rule bounds a name or an id as received; masking can triple it.
ENTRY_MAX, ID_MAX = 3 * 255, 3 * 256
MODEL_KEYS = {"model_reported", "model_reported_source", "model_served"}
# An image the engine drew through its own tool (02 §Harness images `draw:` · 17 §Harness image
# observations): the id its request record gives the call, and the model that drew it.
DRAW_KEYS = {"model"}
DRAW_ID = re.compile(r"nika-draw-[1-9][0-9]*")
DRAW_PROVIDERS = None  # read once from the schema's draw model pattern (draw_providers)
DRAW_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def nullable_text(value):
    return value is None or isinstance(value, str)


def bounded_text(value, limit):
    return isinstance(value, str) and 0 < len(value.encode("utf-8")) <= limit


def saved_path_valid(path):
    """The path the engine wrote, as its save names it; the reader never opens it."""
    return isinstance(path, str) and bool(path) and "\x00" not in path


def folder_valid(image):
    """The session-folder receipt: no call carried the bytes, and the engine read the file."""
    entry = image["folder_entry"]
    request = image["request_tool_call_id"]
    return isinstance(image["seat"], str) and image["seat"] in FOLDER_SEATS \
        and image["tool_call_id"] is None \
        and image["reported_saved_path"] is None and image["file_verified"] is True \
        and isinstance(image["mime_type"], str) and image["mime_type"] in FOLDER_TYPES \
        and image["storage"] != "none" \
        and integer(image["received_bytes"], 1) and image["received_bytes"] <= FOLDER_MAX_BYTES \
        and bounded_text(entry, ENTRY_MAX) and entry not in {".", ".."} \
        and "/" not in entry and "\x00" not in entry \
        and integer(image["file_mtime_ms"]) and image["file_mtime_ms"] < 2 ** 64 \
        and (request is None or bounded_text(request, ID_MAX))


# The images.draw model pattern's place in schemas/workflow.schema.json (as
# scripts/canon-projectors.py writes it).
DRAW_MODEL_PATH = ("$defs", "agent", "properties", "images", "properties", "draw",
                   "properties", "model", "pattern")


def providers_from_pattern(pattern):
    """The providers a draw model pattern lists, `^(<provider>|...)/` and its name rule, or
    ValueError naming the schema node when the node is absent or has another shape: a reader
    that took no provider from it would refuse every drawn image without saying why."""
    listed = re.fullmatch(r"\^\(([a-z0-9]+(?:\|[a-z0-9]+)*)\)/.*", pattern) \
        if isinstance(pattern, str) else None
    if listed is None:
        raise ValueError("schemas/workflow.schema.json#/" + "/".join(DRAW_MODEL_PATH)
                         + " is not a ^(<provider>|...)/ model pattern")
    return frozenset(listed.group(1).split("|"))


def draw_providers():
    """The providers nika:image_generate takes, read from the workflow schema's images.draw
    model pattern (schemas/workflow.schema.json): the projection of canon/model-providers.yaml
    that scripts/canon-projectors.py writes and its --check holds equal to that list. JSON, so
    the reader needs nothing past the standard library."""
    global DRAW_PROVIDERS
    if DRAW_PROVIDERS is None:
        import json
        import pathlib
        node = json.loads((pathlib.Path(__file__).resolve().parents[1]
                           / "schemas/workflow.schema.json").read_text())
        for key in DRAW_MODEL_PATH:
            node = node.get(key) if isinstance(node, dict) else None
        DRAW_PROVIDERS = providers_from_pattern(node)
    return DRAW_PROVIDERS


def draw_valid(image):
    """The receipt of an image the engine drew: its bytes came from the image model's provider,
    no file was read and no path reported, and its id is the one its request record gives."""
    model = image["model"]
    provider, _, name = model.partition("/") if isinstance(model, str) else ("", "", "")
    return isinstance(image["tool_call_id"], str) and DRAW_ID.fullmatch(image["tool_call_id"]) \
        and image["reported_saved_path"] is None and image["file_verified"] is False \
        and isinstance(image["mime_type"], str) and image["mime_type"] in DRAW_TYPES \
        and image["storage"] != "none" and integer(image["received_bytes"], 1) \
        and provider in draw_providers() and bool(name) \
        and not any(c.isspace() or c == "$" for c in name)


REQUEST_V1_KEYS = frozenset({"schema", "source", "tool_call_id", "recognizer", "prompt_role",
                             "prompt", "prompt_bytes", "prompt_cut", "in_sent_prompt", "status"})
REQUEST_V2_KEYS = REQUEST_V1_KEYS | {"verbatim", "matched_prefix_bytes", "references",
                                     "references_more", "references_outside"}
REQUEST_V3_KEYS = REQUEST_V2_KEYS | {"request_sent"}


def request_valid(record):
    """17 §Harness image requests: the keys and sources each version admits. A record a harness
    reported is @2 (or an earlier @1, without the five later keys); a nika.draw record is @3
    alone, source engine_served, with a boolean request_sent; any other pairing is malformed."""
    if not isinstance(record, dict):
        return False
    schema = record.get("schema")
    served = record.get("source") == "engine_served" or record.get("recognizer") == "nika.draw"
    if schema == "nika/harness-image-request-observation@3":
        return set(record) == REQUEST_V3_KEYS and record["source"] == "engine_served" \
            and record["recognizer"] == "nika.draw" and type(record["request_sent"]) is bool
    if schema == "nika/harness-image-request-observation@2":
        return set(record) == REQUEST_V2_KEYS and not served \
            and record["source"] == "harness_reported"
    if schema == "nika/harness-image-request-observation@1":
        return set(record) == REQUEST_V1_KEYS and not served \
            and record["source"] == "harness_reported" \
            and record["recognizer"] != "antigravity.generate_image" \
            and record["prompt_role"] != "tool_prompt"
    return False


def image_valid(image):
    """A well-typed receipt; a bare savedPath or missing blob cannot mean stored."""
    if not isinstance(image, dict):
        return False
    keys = set(image) - {"saved_path"}
    if "saved_path" in image and (not saved_path_valid(image["saved_path"])
                                  or image.get("storage") == "none"):
        return False
    if image.get("source") == "seat_session_folder":
        if keys != IMAGE_KEYS | FOLDER_KEYS or not folder_valid(image):
            return False
    elif image.get("source") == "engine_draw":
        if keys != IMAGE_KEYS | DRAW_KEYS or not draw_valid(image):
            return False
    elif keys != IMAGE_KEYS or image["source"] != "harness_reported" \
            or image["file_verified"] is not False or not isinstance(image["tool_call_id"], str):
        return False
    # 17 §Harness image observations: an image the engine drew is the one `@2` observation, the
    # only version that names `engine_draw` and holds `model`; every other one stays `@1`.
    schema = ("nika/harness-image-observation@2" if image.get("source") == "engine_draw"
              else "nika/harness-image-observation@1")
    if image["schema"] != schema \
            or image["permission_evidence"] != "separate permit_checked frames":
        return False
    for key in ("mime_type", "storage_failure", "reported_saved_path"):
        if not nullable_text(image[key]):
            return False
    state, size, blob = image["storage"], image["received_bytes"], image["blob"]
    if state == "none":
        return size is None and blob is None and image["received_sha256"] is None \
            and image["storage_failure"] is None
    if not integer(size) or not isinstance(image["received_sha256"], str) \
            or not re.fullmatch(r"[0-9a-f]{64}", image["received_sha256"]):
        return False
    if state == "failed":
        return blob is None and isinstance(image["storage_failure"], str)
    if state == "unconfirmed":
        return blob is None and image["storage_failure"] is None
    return state == "stored" and image["storage_failure"] is None \
        and isinstance(blob, dict) and set(blob) == {"hash", "size", "mime_type"} \
        and isinstance(blob["hash"], str) and re.fullmatch(r"blake3:[0-9a-f]{64}", blob["hash"]) \
        and integer(blob["size"]) and blob["size"] == size \
        and isinstance(blob["mime_type"], str) and bool(blob["mime_type"]) \
        and (image["mime_type"] is None or image["mime_type"] == blob["mime_type"])


def row_valid(row):
    return isinstance(row, dict) and set(row) == {"attempt", "iteration", "image"} \
        and integer(row["attempt"], 1) \
        and (row["iteration"] is None or integer(row["iteration"])) \
        and image_valid(row["image"])


def validate_expected(expected):
    """Fixture mistakes refuse before the first engine command, including unknown keys."""
    if not isinstance(expected, dict) or not expected:
        raise ValueError("harness_media must be a nonempty task map")
    for task, claim in expected.items():
        if not isinstance(task, str) or not task or not isinstance(claim, dict) \
                or set(claim) != {"observations", "terminal_count", "complete", "model"}:
            raise ValueError("harness_media task requires observations, terminal_count, complete, model")
        rows, count = claim["observations"], claim["terminal_count"]
        if not isinstance(rows, list) or any(row is not None and not row_valid(row) for row in rows):
            raise ValueError("harness_media observations must be receipt rows or null for malformed frames")
        if count is not None and not integer(count):
            raise ValueError("harness_media terminal_count must be a nonnegative integer or null")
        if type(claim["complete"]) is not bool:
            raise ValueError("harness_media complete must be a boolean")
        if claim["complete"] and (count != len(rows) or any(row is None for row in rows)):
            raise ValueError("complete media requires an exact terminal count and well-formed observations")
        model = claim["model"]
        if not isinstance(model, dict) or set(model) != MODEL_KEYS \
                or not all(nullable_text(model[key]) for key in MODEL_KEYS) \
                or model["model_reported_source"] not in SOURCE | {None} \
                or model["model_served"] is not None:
            raise ValueError("harness model assertions preserve reports and require served identity absent")


def fields_of(event):
    fields = event.get("fields")
    if not isinstance(fields, list):
        raise ValueError("event fields must be an array")
    result = {}
    for field in fields:
        if not isinstance(field, dict) or set(field) != {"key", "value"} \
                or not isinstance(field["key"], str) or field["key"] in result:
            raise ValueError("malformed or duplicate event field")
        result[field["key"]] = field["value"]
    return result


def compare_journal(raw, expected, loads, equal):
    """Compare explicit facts, with no path access, pricing, permission or model inference."""
    states = {}
    try:
        for line in raw.splitlines():
            if not line.strip():
                continue
            event = loads(line.decode("utf-8"))
            if not isinstance(event, dict):
                raise ValueError("event must be an object")
            kind = event.get("kind")
            fields = fields_of(event)
            if kind == "workflow_started":
                states.clear()
                continue
            task = fields.get("task")
            if not isinstance(task, str) or task not in expected:
                continue
            if kind in {"task_started", "task_cache_hit"}:
                states[task] = {"observations": [], "terminal_count": None, "model": {},
                                "started": True, "terminal": False, "bad": False}
                continue
            state = states.setdefault(task, {"observations": [], "terminal_count": None,
                                             "model": {}, "started": False,
                                             "terminal": False, "bad": True})
            if kind == "agent_image_observed":
                state["bad"] |= state["terminal"]
                image = fields.get("harness_image")
                try:
                    image = loads(image) if isinstance(image, str) \
                        and len(image.encode("utf-8")) <= 64 * 1024 else None
                except (ValueError, TypeError):
                    image = None
                row = {"image": image, "attempt": fields.get("attempt"),
                       "iteration": fields.get("iteration")}
                state["observations"].append(row if row_valid(row) else None)
            elif kind in {"task_completed", "task_failed", "task_skipped"}:
                state["bad"] |= state["terminal"]
                state["terminal"] = True
                count = fields.get("harness_media_count")
                state["terminal_count"] = count if integer(count) else None
                state["model"] = {key: fields.get(key) for key in MODEL_KEYS}
        differences = []
        for task, wanted in expected.items():
            state = states.get(task)
            if state is None:
                differences.append(f"harness_media {task}: task evidence absent")
                continue
            rows, count = state["observations"], state["terminal_count"]
            got = {"observations": rows, "terminal_count": count, "model": state["model"],
                   "complete": state["started"] and state["terminal"] and not state["bad"]
                   and count == len(rows) and all(row is not None for row in rows)}
            if not equal(got, wanted):
                differences.append(f"harness_media {task}: journal receipts differ from expectation")
        return differences
    except (ValueError, TypeError, UnicodeError) as error:
        return [f"harness_media: unreadable journal evidence ({error})"]
