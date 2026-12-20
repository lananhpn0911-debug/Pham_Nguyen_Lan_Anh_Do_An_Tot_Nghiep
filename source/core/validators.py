from pydantic import ValidationError

from models.records import MODELS, PARENT, identity


def validate(table: str, rows: list, data: dict, complete=True) -> list[dict]:
    """Validate schema, unique keys, lineage and generated coverage."""
    if not isinstance(rows, list) or (complete and not rows):
        raise ValueError("Cần một danh sách JSON có dữ liệu.")
    try:
        result = [MODELS[table].model_validate(x).model_dump() for x in rows]
    except ValidationError as exc:
        raise ValueError(
            "Thiếu hoặc sai trường " + str(exc.errors()[0]["loc"])
        ) from None
    if len({identity(table, x) for x in result}) != len(result):
        raise ValueError("Trùng ID hoặc nhiều Test Plan.")
    if table == "test_cases":
        from services.rule_checks import fingerprint

        if len({(x["scenario_id"], fingerprint(x)) for x in result}) != len(result):
            raise ValueError("Trùng nội dung trong Scenario.")
    if table in PARENT:
        parent = PARENT[table]
        lookup = {identity(parent, x): x for x in data[parent]}
        refs = {identity(parent, x) for x in result}
        if refs - lookup.keys() or (complete and refs != lookup.keys()):
            raise ValueError("ID liên kết không hợp lệ hoặc thiếu độ bao phủ.")
        if table == "test_cases":
            for x in result:
                if lookup[x["scenario_id"]]["requirement_id"] != x["requirement_id"]:
                    raise ValueError("Requirement ID không khớp Scenario.")
    return result
