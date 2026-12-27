from __future__ import annotations

from app.domain.doc_schema_catalog.common import DocTypeSchema, FieldSpec, SectionSpec

_VRK_SECTIONS = (
    SectionSpec(
        key="repair_docs_data",
        title_rus="Ведомость документов для ремонта (ВРК)",
        title_eng="List of repair documents (VRK)",
        fields=(
            FieldSpec(
                key="product_docs",
                title_rus="Документы на изделие",
                title_eng="Documents for the product",
                kind="dict_list_bi",
                required=True,
                dict_keys=("designation", "name", "note"),
                example_rus=[{"designation": "...", "name": "...", "note": ""}],
                example_eng=[{"designation": "...", "name": "...", "note": ""}],
            ),
            FieldSpec(
                key="component_docs",
                title_rus="Документы на составные части изделия",
                title_eng="Documents for the product's components",
                kind="dict_list_bi",
                required=False,
                dict_keys=("designation", "name", "note"),
                example_rus=[],
                example_eng=[],
            ),
        ),
    ),
)

_ZIK_SECTIONS = (
    SectionSpec(
        key="zik_repair_data",
        title_rus="Ведомость ЗИП на ремонт (ЗИК)",
        title_eng="List of spare parts for repair (ZIK)",
        fields=(
            FieldSpec(
                key="spare_parts",
                title_rus="Запасные части",
                title_eng="Spare parts",
                kind="dict_list_bi",
                required=True,
                dict_keys=("designation", "name", "quantity", "note"),
                example_rus=[{"designation": "...", "name": "Комплект уплотнений", "quantity": "1 компл.", "note": ""}],
                example_eng=[{"designation": "...", "name": "Seal kit", "quantity": "1 set", "note": ""}],
            ),
            FieldSpec("tools", "Инструмент", "Tools", "dict_list_bi", False, dict_keys=("designation", "name", "quantity", "note"), example_rus=[], example_eng=[]),
            FieldSpec("accessories", "Принадлежности", "Accessories", "dict_list_bi", False, dict_keys=("designation", "name", "quantity", "note"), example_rus=[], example_eng=[]),
            FieldSpec("materials", "Материалы", "Materials", "dict_list_bi", False, dict_keys=("designation", "name", "quantity", "note"), example_rus=[], example_eng=[]),
        ),
    ),
)

_ZK_SECTIONS = (
    SectionSpec(
        key="zk_repair_data",
        title_rus="Нормы расхода запасных частей (ЗК)",
        title_eng="Spare parts consumption norms (ZK)",
        fields=(
            FieldSpec(
                key="spare_parts",
                title_rus="Запасные части",
                title_eng="Spare parts",
                kind="dict_list_bi",
                required=True,
                dict_keys=("designation", "name", "rate", "note"),
                example_rus=[{"designation": "...", "name": "Комплект уплотнений", "rate": "1 компл.", "note": "На 1 ремонт"}],
                example_eng=[{"designation": "...", "name": "Seal kit", "rate": "1 set", "note": "Per 1 repair"}],
            ),
            FieldSpec("tools", "Инструмент", "Tools", "dict_list_bi", False, dict_keys=("designation", "name", "rate", "note"), example_rus=[], example_eng=[]),
            FieldSpec("accessories", "Принадлежности", "Accessories", "dict_list_bi", False, dict_keys=("designation", "name", "rate", "note"), example_rus=[], example_eng=[]),
        ),
    ),
)

_MK_SECTIONS = (
    SectionSpec(
        key="mk_repair_data",
        title_rus="Нормы расхода материалов на ремонт (МК)",
        title_eng="Materials consumption norms for repair (MK)",
        fields=(
            FieldSpec(
                key="materials",
                title_rus="Материалы",
                title_eng="Materials",
                kind="dict_list_bi",
                required=True,
                dict_keys=("designation", "name", "rate", "note"),
                example_rus=[{"designation": "ГОСТ 4643-75", "name": "Ветошь обтирочная", "rate": "0,5 кг", "note": "На 1 ремонт"}],
                example_eng=[{"designation": "ГОСТ 4643-75", "name": "Cleaning rags", "rate": "0.5 kg", "note": "Per 1 repair"}],
            ),
        ),
    ),
)

REPAIR_LISTS_SCHEMAS: dict[str, DocTypeSchema] = {
    "vrk": DocTypeSchema("vrk", "ВРК", "vrk_rules.md", "vrk_example.md", _VRK_SECTIONS, auto_managed=True),
    "vrs": DocTypeSchema("vrs", "ВРС", "vrk_rules.md", "vrk_example.md", _VRK_SECTIONS, auto_managed=True),
    "zik": DocTypeSchema("zik", "ЗИК", "zik_rules.md", "zik_example.md", _ZIK_SECTIONS),
    "zis": DocTypeSchema("zis", "ЗИС", "zik_rules.md", "zik_example.md", _ZIK_SECTIONS),
    "zk": DocTypeSchema("zk", "ЗК", "zk_rules.md", "zk_example.md", _ZK_SECTIONS),
    "zs": DocTypeSchema("zs", "ЗС", "zk_rules.md", "zk_example.md", _ZK_SECTIONS),
    "mk": DocTypeSchema("mk", "МК", "mk_rules.md", "mk_example.md", _MK_SECTIONS),
    "ms": DocTypeSchema("ms", "МС", "mk_rules.md", "mk_example.md", _MK_SECTIONS),
}
