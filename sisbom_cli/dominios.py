"""Domínios de dados do efetivo e consolidação em planilha.

O módulo `ficha` cobre os dados pessoais. Aqui ficam os demais domínios
funcionais (cursos, férias, licenças, medalhas, comportamento, situação,
MATBEL/PPE, documentos) e a consolidação de tudo em uma planilha por lotação.

Consultas genéricas: o tipo de retorno é resolvido por introspecção e os
campos lidos são o cruzamento entre candidatos e o tipo real — assim uma
mudança de schema não vira erro cego.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import click

from .client import SISBOMClient
from .ficha import COLUMNS, FIELDS, dig, unit_of

PAUSA = 1.2

DOMINIOS = [
    {
        "chave": "cursos",
        "titulo": "Cursos",
        "consulta": "MilitarCursos",
        "args": {"str_busca": ""},
        "joins": ["militar_id"],
        "campos": [
            "str_nome",
            "str_sigla",
            "str_tipo",
            "str_categoria",
            "str_instituicao",
            "status",
            "dt_conclusao",
            "int_cargahoraria",
            "flo_mediafinal",
            "flo_carga_pontuacao",
        ],
    },
    {
        "chave": "ferias",
        "titulo": "Férias",
        "consulta": "FeriasLotacao",
        "args": {},
        "joins": ["_militar"],
        "campos": [
            "periods.str_ano",
            "periods.dt_inicio",
            "periods.dt_fim",
            "periods.int_dias",
            "periods.active",
            "periods.str_justificativa",
        ],
    },
    {
        "chave": "licencas",
        "titulo": "Licenças",
        "consulta": "MilitarLicencas",
        "args": {},
        "joins": ["_militar"],
        "campos": [
            "tipo_licenca_id",
            "dt_inicio",
            "dt_fim",
            "int_dias",
            "active",
            "str_justificativa",
        ],
    },
    {
        "chave": "medalhas",
        "titulo": "Medalhas",
        "consulta": "MilitarMedalhas",
        "args": {},
        "joins": ["militar_id"],
        "campos": ["str_nome", "str_doe", "dt_medalha", "dt_doe"],
    },
    {
        "chave": "elogios",
        "titulo": "Elogios",
        "consulta": "Elogios",
        "args": {},
        "joins": ["_militares"],
        "campos": [
            "str_tipo",
            "str_resumo",
            "str_elogiador_nome",
            "str_elogiador_funcao",
        ],
    },
    {
        "chave": "comportamento",
        "titulo": "Comportamento",
        "consulta": "MilitarComportamentos",
        "args": {},
        "joins": ["militar_id"],
        "campos": [
            "str_comportamento",
            "str_boletim",
            "dt_acontar_de",
            "dt_publicacao",
        ],
    },
    {
        "chave": "situacoes",
        "titulo": "Situações e afastamentos",
        "consulta": "MilitarSituacaos",
        "args": {},
        "joins": ["_militar"],
        "campos": [
            "str_tipo",
            "str_situacao",
            "dt_inicio",
            "dt_fim",
            "bo_transito",
            "dt_transito_inicio",
            "dt_transito_fim",
            "str_descricao",
        ],
    },
    {
        "chave": "matbel",
        "titulo": "MATBEL / PPE",
        "consulta": "MatbelMilitares",
        "args": {"str_busca": ""},
        "joins": ["_militar"],
        "campos": [
            "str_status_resumo",
            "n_armas",
            "n_aguardando_renov",
            "n_finalizadas",
            "n_perdidas",
            "bo_sem_consulta",
            "bo_consulta_vencida",
            "dt_ult_consulta",
        ],
    },
    {
        "chave": "beneficiarios",
        "titulo": "Beneficiários e dependentes",
        "consulta": "MilitarBeneficiarioRegistros",
        "args": {},
        "joins": ["_militar"],
        "campos": [
            "status",
            "str_ano",
            "pendencias",
            "bo_sem_beneficiario",
            "n_emissoes",
            "dt_emissao_declaracao",
        ],
    },
    {
        "chave": "sangue",
        "titulo": "Doações de sangue",
        "consulta": "MilitarDoacoesSangues",
        "args": {},
        "joins": ["militar_id"],
        "campos": ["dt_doacao", "str_nome"],
    },
    {
        "chave": "diarias",
        "titulo": "Diárias",
        "consulta": "MilitarDiarias",
        "args": {},
        "joins": ["_escalado", "_executor"],
        "campos": [
            "date",
            "atividade",
            "atividade_extra",
            "dt_inicio_time",
            "dt_fim_time",
        ],
    },
    {
        "chave": "promocoes",
        "titulo": "Promoções",
        "consulta": "MilitarPromocoes",
        "args": {},
        "joins": ["_militar"],
        "campos": ["dt_promocao", "_patente"],
    },
]


def _schema(client: SISBOMClient) -> dict:
    data = client.raw_query(
        "{__schema{queryType{fields{name type{kind name ofType{name kind}}}}}}"
    )
    return data.get("__schema") or {}


def _query_types(schema: dict) -> dict:
    out = {}
    for field in schema.get("queryType", {}).get("fields", []):
        kind = field.get("type") or {}
        name = kind.get("name") or (kind.get("ofType") or {}).get("name")
        if name:
            out[field["name"]] = name
    return out


def _type_fields(client: SISBOMClient, typename: str) -> set[str]:
    data = client.raw_query(
        '{t:__type(name:"%s"){fields{name}}}' % typename.replace('"', "")
    )
    fields = (data.get("t") or {}).get("fields") or []
    return {f["name"] for f in fields}


def _field_type(client: SISBOMClient, typename: str, field: str) -> str | None:
    data = client.raw_query(
        '{t:__type(name:"%s"){fields{name type{kind name ofType{name}}}}}' % typename
    )
    for item in (data.get("t") or {}).get("fields", []):
        if item["name"] == field:
            kind = item.get("type") or {}
            return kind.get("name") or (kind.get("ofType") or {}).get("name")
    return None


def _nested(client: SISBOMClient, typename: str, path: str) -> bool:
    """Verifica se o caminho aninhado (ex.: periods.dt_inicio) existe."""
    parts = path.split(".")
    current = typename
    for position, part in enumerate(parts):
        available = _type_fields(client, current)
        if part not in available:
            return False
        if position == len(parts) - 1:
            return True
        current = _field_type(client, current, part) or ""
        if not current:
            return False
    return False


def resolve_domain(client: SISBOMClient, domain: dict, types: dict) -> dict:
    typename = types.get(domain["consulta"])
    if not typename:
        raise RuntimeError(f"Consulta ausente no schema: {domain['consulta']}")
    available = _type_fields(client, typename)
    joins = [j for j in domain["joins"] if j in available]
    if not joins:
        raise RuntimeError(
            f"{domain['titulo']}: nenhum campo de vínculo militar disponível ({domain['joins']})."
        )
    campos: list[str] = []
    simples: list[str] = []
    aninhados: dict[str, list[str]] = {}
    for path in domain["campos"]:
        if "." in path:
            if not _nested(client, typename, path):
                continue
            head, _, leaf = path.rpartition(".")
            aninhados.setdefault(head, [])
            if leaf not in aninhados[head]:
                aninhados[head].append(leaf)
            campos.append(path)
        elif path in available:
            campos.append(path)
            simples.append(path)
    for join in joins:
        if join not in simples:
            simples.append(join)
    selection = list(simples)
    for head, leaves in aninhados.items():
        selection.append(head + " { " + " ".join(leaves) + " }")
    return {
        "tipo": typename,
        "joins": joins,
        "campos": campos,
        "selecao": " ".join(["_id", *selection]),
    }


def fetch(client: SISBOMClient, domain: dict, resolved: dict, args: dict) -> list[dict]:
    # Os argumentos do schema não são uniformemente tipados; enviamos literais
    # na query para evitar divergência entre tipo e variável.
    literais = ", ".join(f"{k}: {json.dumps(v)}" for k, v in args.items())
    chamada = domain["consulta"] + (f"({literais})" if literais else "")
    query = "query{rows:" + chamada + "{" + resolved["selecao"] + "}}"
    data = client.raw_query(query)
    rows = data.get("rows")
    if rows is None:
        raise RuntimeError(f"{domain['titulo']}: consulta sem retorno confirmado.")
    return rows


def _paced(call, *args, **kwargs):
    """Executa com intervalo: o SISBOM devolve HTTP 429 em rajada."""
    time.sleep(PAUSA)
    return call(*args, **kwargs)


def index_by(rows: list[dict], joins: list[str]) -> dict:
    """Índice militar -> registros. Aceita vínculo escalar ou lista."""
    index: dict[str, list[dict]] = {}
    for row in rows:
        for join in joins:
            value = row.get(join)
            if not value:
                continue
            keys = value if isinstance(value, list) else [value]
            for key in keys:
                if key:
                    index.setdefault(str(key), []).append(row)
            break
    return index


def dig_value(row: dict, path: str):
    """Valor em caminho aninhado; listas usam o primeiro elemento."""
    current = row
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list) and current:
            current = current[0]
            if isinstance(current, dict):
                current = current.get(part)
            else:
                return None
        else:
            return None
    return current


def summarize(rows: list[dict], campos: list[str]) -> str:
    parts = []
    for row in rows[:3]:
        values = [str(dig_value(row, c)) for c in campos[:3] if dig_value(row, c)]
        if values:
            parts.append("/".join(values))
    extra = len(rows) - 3
    if extra > 0:
        parts.append(f"+{extra}")
    return "; ".join(parts)


def resolve_lotacao(client: SISBOMClient, ref: str) -> tuple[str, str]:
    """(uuid, ref) da lotação informada, por uuid, ref ou sigla."""
    lots = (
        client.raw_query("{Lotacoes{_id ref str_sigla str_nome}}").get("Lotacoes") or []
    )
    target = re.sub(r"\s+", " ", str(ref)).strip()
    for lot in lots:
        keys = {str(lot.get("_id")), str(lot.get("ref")), str(lot.get("str_sigla"))}
        if target in {re.sub(r"\s+", " ", str(k)).strip() for k in keys if k}:
            return lot["_id"], lot.get("ref") or lot["_id"]
    raise RuntimeError(f"Lotação não localizada: {ref}")


def read_efetivo(client: SISBOMClient, ref: str) -> list[dict]:
    """Efetivo da lotação com os campos pessoais já resolvidos."""
    query = (
        "query($lot:String){militares(active:true, lotacao:$lot){_id str_matricula "
        "str_nomecurto _patente forca_id index lotacao{N1 N2 N3} pessoa{"
        + "str_nome str_telefonecelular str_email"
        + "}}}"
    )
    rows = client.raw_query(query, {"lot": ref}).get("militares") or []
    if not rows:
        raise RuntimeError("Nenhum militar ativo na lotação informada.")
    return rows


def _sheet_name(title: str, book) -> str:
    """Nome de aba: sem caracteres proibidos e sem colisão."""
    clean = re.sub(r"[\\/*?:\[\]]", "-", title).strip("'")[:31] or "Dominio"
    existing = {sheet.title for sheet in book.worksheets}
    if clean not in existing:
        return clean
    for suffix in range(2, 100):
        candidate = f"{clean[: 31 - len(str(suffix)) - 1]}-{suffix}"
        if candidate not in existing:
            return candidate
    raise RuntimeError("Nome de aba indisponivel: " + title)


def write_book(dest: Path, rows: list[dict], domains: list[dict], data: dict) -> dict:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:  # pragma: no cover
        raise RuntimeError(
            "Planilha XLSX exige openpyxl: pip install 'sisbom-cli[planilhas]'."
        ) from None

    book = Workbook()
    index = data["index"]
    fields = [
        f for f in FIELDS if f[2] in {"str_nome", "str_telefonecelular", "str_email"}
    ]
    header = list(COLUMNS) + [field[0] for field in fields]
    for domain in domains:
        header.append(f"{domain['titulo']} (n)")
        header.append(f"{domain['titulo']} (resumo)")

    sheet = book.active
    sheet.title = "Efetivo"
    sheet.append(header)
    fill = PatternFill("solid", fgColor="1F3864")
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for row in rows:
        line = [
            row.get("str_matricula"),
            row.get("str_nomecurto"),
            row.get("_id"),
            unit_of(row),
        ]
        line += [dig(row, field[1]) for field in fields]
        for domain in domains:
            found = index.get(domain["chave"], {}).get(str(row.get("_id")), [])
            line.append(len(found))
            line.append(summarize(found, domain["campos"]))
        sheet.append(line)
    sheet.freeze_panes = "E2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(header))}{sheet.max_row}"
    for position in range(1, len(header) + 1):
        sheet.column_dimensions[get_column_letter(position)].width = 18

    for domain in domains:
        detail = book.create_sheet(_sheet_name(domain["titulo"], book))
        cols = ["Matrícula", "Nome curto", "Identificador", *domain["campos"]]
        detail.append(cols)
        for cell in detail[1]:
            cell.font = Font(bold=True)
        for row in rows:
            found = index.get(domain["chave"], {}).get(str(row.get("_id")), [])
            for item in found:
                detail.append(
                    [
                        row.get("str_matricula"),
                        row.get("str_nomecurto"),
                        row.get("_id"),
                        *[dig_value(item, c) for c in domain["campos"]],
                    ]
                )
        detail.freeze_panes = "A2"

    notes = book.create_sheet("Instruções")
    notes.append(["Planilha consolidada de efetivo, gerada do SISBOM."])
    notes.append(
        [
            "Aba Efetivo: uma linha por militar com dados pessoais e indicadores por domínio."
        ]
    )
    notes.append(["Abas por domínio: registros brutos de cada consulta."])
    notes.append(["Coluna (n): quantidade de registros; (resumo): até três registros."])
    notes.append(["Colunas sem valor: ausência no SISBOM, não erro de coleta."])
    notes.append(
        ["Campos do tipo podem mudar no servidor; a introspecção define o que é lido."]
    )
    notes.column_dimensions["A"].width = 110

    temp = dest.with_suffix(dest.suffix + ".tmp")
    # Conteúdo da API é dado, nunca fórmula de planilha.
    for sheet in book.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type == "f":
                    cell.data_type = "s"
    book.save(temp)
    temp.chmod(0o600)
    temp.replace(dest)
    return {
        "dest": str(dest),
        "militares": len(rows),
        "dominios": [d["chave"] for d in domains],
        "colunas": len(header),
    }


@click.group()
def dominios():
    """Domínios funcionais do efetivo e planilha consolidada."""


@dominios.command("catalogo")
@click.option("--online", is_flag=True, help="Resolver tipos e campos no servidor.")
@click.option("--json", "as_json", is_flag=True)
def catalogo_cmd(online, as_json):
    """Domínios disponíveis, consultas de origem e campos candidatos."""
    if not online:
        data = {
            "dominios": [
                {k: v for k, v in domain.items() if k != "args"}
                | {"args": domain["args"]}
                for domain in DOMINIOS
            ],
            "observacoes": [
                "Campos definitivos são resolvidos por introspecção do tipo de retorno.",
                "Vinculo militar por _militar, militar_id ou equivalente disponível.",
                "Registros sem vínculo direto são contados por domínio.",
            ],
        }
        if as_json:
            click.echo(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            for domain in data["dominios"]:
                click.echo(
                    f"{domain['titulo']:<26} {domain['consulta']:<24} "
                    f"vínculo: {', '.join(domain['joins'])}"
                )
        return
    with SISBOMClient() as client:
        client.login()
        schema = _schema(client)
        types = _query_types(schema)
        rows = []
        for domain in DOMINIOS:
            try:
                resolved = resolve_domain(client, domain, types)
                rows.append(
                    {
                        "titulo": domain["titulo"],
                        "consulta": domain["consulta"],
                        "tipo": resolved["tipo"],
                        "vinculo": resolved["joins"],
                        "campos": resolved["campos"],
                    }
                )
            except RuntimeError as error:
                rows.append(
                    {
                        "titulo": domain["titulo"],
                        "consulta": domain["consulta"],
                        "erro": str(error),
                    }
                )
    click.echo(json.dumps(rows, ensure_ascii=False, indent=2))


@dominios.command("planilha")
@click.argument("lotacao")
@click.option("--dest", type=click.Path(path_type=Path), required=True)
@click.option(
    "--dominio", "only", multiple=True, help="Restringir a domínios (repetível)."
)
def planilha_cmd(lotacao, dest, only):
    """Planilha consolidada do efetivo da lotação, com todos os domínios."""
    with SISBOMClient() as client:
        client.login()
        uuid, ref = resolve_lotacao(client, lotacao)
        rows = read_efetivo(client, ref)
        schema = _schema(client)
        types = _query_types(schema)
        chosen = [d for d in DOMINIOS if d["chave"] in (only or ("cursos",))]
        if only and len(chosen) != len(set(only)):
            raise click.ClickException(
                "Domínio desconhecido: "
                + ", ".join(sorted(set(only) - {d["chave"] for d in DOMINIOS}))
            )
        index = {}
        report = []
        for domain in chosen:
            resolved = resolve_domain(client, domain, types)
            args = dict(domain["args"])
            if domain["consulta"] == "FeriasLotacao":
                args = {"_lotacao": uuid}
            try:
                found = _paced(fetch, client, domain, resolved, args)
            except RuntimeError as error:
                report.append({"dominio": domain["chave"], "erro": str(error)})
                continue
            index[domain["chave"]] = index_by(found, resolved["joins"])
            report.append(
                {
                    "dominio": domain["chave"],
                    "consulta": domain["consulta"],
                    "tipo": resolved["tipo"],
                    "registros": len(found),
                    "vinculo": resolved["joins"],
                }
            )
    if any("erro" in entry for entry in report):
        raise click.ClickException("Exportação incompleta; nenhuma planilha gravada.")
    result = write_book(dest, rows, chosen, {"index": index})
    result["dominios"] = report
    click.echo(json.dumps(result, ensure_ascii=False))
