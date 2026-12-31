"""Data gaps the adapters report, each with a stable code.

Pages in other languages look the code up. Parameters repeat only what the
sentence itself says.
"""

GAPS = {
    "gap_adapter_failed": "無法確認知識庫讀權、查詢條件或站點設定。",
    "gap_deployment_missing": "部分服務查無可讀的生效版本。",
    "gap_snapshot_missing": "部分已部署版本尚無可讀的正式快照。",
    "gap_entity_limit": "部分實體超過查詢上限，關聯可能不完整。",
    "gap_version_empty": "部分版本查無可讀的操作或欄位。",
    "gap_text_search_only": "部分版本無向量結果，已使用文字檢索。",
    "gap_extraction_unresolved": "{service}@{version} 的擷取結果有未解析項目（{kind}）。",
    "gap_relation_unreadable": "部分關聯無可讀的操作，未展開。",
    "gap_relation_foreign": "部分關聯的證據屬於其他快照，無法標為消費端來源。",
    "gap_relation_unproven": "部分關聯缺少可讀證據，未展開。",
    "gap_ci_snapshot_unmatched": "{service}@{version} 缺少唯一且相符的 CI 清單與快照，僅使用知識庫。",
    "gap_ci_codegraph_missing": "{service}@{version} 缺少可用的同版 CodeGraph。",
    "gap_ci_mapping_unverified": "{service}@{version} 的 CI 補充對照無法核對。",
    "gap_ci_mapping_mismatch": "部分 CI 對照與可讀契約不符，無法確認用途。",
    "gap_java_scope_unknown": "部分 Java 呼叫無法確認同版方法範圍，保留候選。",
    "gap_source_unverified": "部分同版來源或符號範圍無法核對，保留可讀呼叫證據。",
    "internals_unavailable": "無法取得這個版本的內部方法。",
    "internals_index_missing": "缺少可核對的同版 CodeGraph 索引。",
    "internals_entry_unknown": "無法由可讀證據確認唯一的入口方法。",
    "internals_location_unverified": "部分方法的檔案位置無法核對，未列入。",
}


class Gap(str):
    """The sentence itself. Equal sentences stay equal in sets."""

    def __new__(cls, code, **params):
        gap = super().__new__(cls, GAPS[code].format(**params))
        gap.note = {"code": code, **({"params": params} if params else {})}
        return gap


def listed(gaps):
    """The fields of an answer. The codes follow the order of the sentences."""
    return {"gaps": list(gaps), **({"gapCodes": [gap.note for gap in gaps]} if gaps else {})}
