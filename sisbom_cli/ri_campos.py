# Fields visible in the gestor form, not the full mutation input.
from datetime import date
import re

DIR = ("diretoria_id", "diretoria_nome")
UNIT = DIR + ("setor_id", "setor_nome")
TYPES = {
    "legislacao": ("data_legislacao", "tipo_legislacao", "status_legislacao") + DIR,
    "manual": ("data_manual",) + UNIT,
    "planos": UNIT,
    "pop_popi": ("data_pop", "status_pop") + DIR,
    "mapeamento": ("tipo_processo",) + UNIT,
    "gestao_riscos": UNIT,
    "competencias": UNIT,
    "producao_academica": ("tipo_trabalho", "data_trabalho"),
    "revogadas": ("tipo_original", "data_revogacao"),
}
CHOICES = {
    "tipo_legislacao": [
        "Portaria",
        "Regulamento",
        "Decreto",
        "Lei",
        "Instrução Normativa",
        "Norma",
    ],
    "status_legislacao": ["Vigente", "Revogada"],
    "status_pop": ["Vigente", "Revogado"],
    "tipo_processo": ["Finalístico", "Apoio", "Gerencial"],
    "tipo_trabalho": [
        "Monografia",
        "Artigo",
        "Dissertação de Mestrado",
        "Tese de Doutorado",
    ],
    "tipo_original": [t for t in TYPES if t != "revogadas"],
}
FORMATS = {
    "data_legislacao": "YYYY-MM-DD",
    "data_pop": "YYYY-MM",
    "data_manual": "YYYY-MM",
    "data_revogacao": "YYYY-MM",
    "data_trabalho": "1990–2099",
}


def classification(item):
    kind = item.get("tipo")
    if kind not in TYPES:
        raise RuntimeError("Tipo não reconhecido.")
    allowed = {
        "tipo",
        "nome_proposto",
        "tema",
        "arquivo_local",
        "sha256",
        "text_sha256",
        "id_fonte",
        "ano_edicao",
        *TYPES[kind],
    }
    if set(item) - allowed:
        raise RuntimeError(
            "Campo não autorizado para este tipo: "
            + ", ".join(sorted(set(item) - allowed))
        )
    result = {}
    for key in TYPES[kind]:
        v = item.get(key)
        if v is None or v == "":
            continue
        if not isinstance(v, str) or not v.strip():
            raise RuntimeError("Texto esperado: " + key)
        v = v.strip()
        if key in CHOICES and v not in CHOICES[key]:
            raise RuntimeError("Opção inválida: " + key)
        if key in FORMATS:
            try:
                if key == "data_trabalho":
                    if not re.fullmatch(r"199[0-9]|20[0-9]{2}", v):
                        raise ValueError
                else:
                    full = v if key == "data_legislacao" else v + "-01"
                    if date.fromisoformat(full).isoformat() != full:
                        raise ValueError
            except ValueError:
                raise RuntimeError(key + " exige " + FORMATS[key]) from None
        result[key] = v
    for code, label in (DIR, UNIT[2:]):
        if (code in result) != (label in result):
            raise RuntimeError("Informe ID e nome juntos: " + code)
    if "setor_id" in result and "diretoria_id" not in result:
        raise RuntimeError("Setor exige diretoria.")
    return result


def units(client):
    rows = client.gql(
        "query { Lotacoes { _id ref _pai externo str_sigla_extenso str_sigla str_nome } }"
    )["Lotacoes"]
    return [
        {
            "diretoria_id": d["_id"],
            "diretoria_nome": (d.get("str_sigla_extenso") or "").split(" — ")[0].strip()
            or d.get("str_sigla")
            or d.get("str_nome"),
            "setores": [
                {
                    "setor_id": s["_id"],
                    "setor_nome": s.get("str_sigla") or s.get("str_nome"),
                }
                for s in rows
                if d.get("ref") and s.get("_pai") == d["ref"]
            ],
        }
        for d in rows
        if not d.get("_pai") and not d.get("externo")
    ]


def check_unit(payload, tree):
    if not payload.get("diretoria_id"):
        return
    for d in tree:
        if all(payload[k] == d[k] for k in DIR) and (
            "setor_id" not in payload
            or any(all(payload[k] == s[k] for k in UNIT[2:]) for s in d["setores"])
        ):
            return
    raise RuntimeError("Diretoria/setor não conferem com Lotacoes.")
