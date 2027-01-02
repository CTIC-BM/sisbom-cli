"""Ficha de dados pessoais: catálogo, planilha de coleta e consolidação.

Fontes: tela oficial CRH "ficha" (forms InfoForm/AddressForm/ContactForm e
RGForm) e schema GraphQL (Militar, Pessoa, Endereco, ContatoEmergencia,
UserInput). Aplanilhamento de CPF, senha e login é proibido.

Fluxo: `ficha campos` (catálogo) -> `ficha planilha` (planilha xlsx com os
valores atuais e as lacunas) -> o militar preenche -> `ficha conferir`
(diferenças) -> `ficha aplicar` (consolida com --confirm HASH).
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import click

from .client import SISBOMClient

# colunas da planilha: (rótulo, caminho na API, chave em UserInput, obrigatório
# na tela oficial, regra de preenchimento, grupo)
FIELDS: list[tuple[str, str, str, bool, str, str]] = [
    ("Nome completo", "pessoa.str_nome", "str_nome", True, "texto", "Pessoal"),
    (
        "Nome social",
        "pessoa.str_nome_social",
        "str_nome_social",
        False,
        "texto",
        "Pessoal",
    ),
    (
        "Data de nascimento",
        "pessoa.dt_nascimento",
        "dt_nascimento",
        True,
        "AAAA-MM-DD",
        "Pessoal",
    ),
    ("Sexo", "pessoa.str_sexo", "str_sexo", True, "texto", "Pessoal"),
    (
        "Tipo sanguíneo",
        "pessoa.str_tipo_sanguineo",
        "str_tipo_sanguineo",
        True,
        "texto",
        "Pessoal",
    ),
    ("Etnia", "pessoa.str_etnia", "str_etnia", True, "texto", "Pessoal"),
    ("Filiação pai", "pessoa.filiacao_pai", "filiacao_pai", True, "texto", "Pessoal"),
    ("Filiação mãe", "pessoa.filiacao_mae", "filiacao_mae", True, "texto", "Pessoal"),
    (
        "Naturalidade UF",
        "pessoa.naturalidade.uf",
        "naturalidade_uf",
        True,
        "2 letras",
        "Pessoal",
    ),
    (
        "Naturalidade cidade",
        "pessoa.naturalidade.cidade",
        "naturalidade_cidade",
        True,
        "texto",
        "Pessoal",
    ),
    ("Opção religiosa", "pessoa.op_religiao", "op_religiao", True, "texto", "Pessoal"),
    ("Estado civil", "pessoa.est_civil", "est_civil", True, "texto", "Pessoal"),
    (
        "Escolaridade",
        "pessoa.str_escolaridade",
        "str_escolaridade",
        False,
        "texto",
        "Pessoal",
    ),
    (
        "Escolaridade status",
        "pessoa.str_escolaridade_status",
        "str_escolaridade_status",
        False,
        "texto",
        "Pessoal",
    ),
    ("CEP", "pessoa.endereco.str_cep", "str_cep", True, "8 dígitos", "Endereço"),
    (
        "Endereço",
        "pessoa.endereco.str_endereco",
        "str_endereco",
        True,
        "texto",
        "Endereço",
    ),
    ("Número", "pessoa.endereco.str_numero", "str_numero", True, "texto", "Endereço"),
    (
        "Complemento",
        "pessoa.endereco.str_complemento",
        "str_complemento",
        False,
        "texto",
        "Endereço",
    ),
    ("Bairro", "pessoa.endereco.str_bairro", "str_bairro", True, "texto", "Endereço"),
    ("Cidade", "pessoa.endereco.str_cidade", "str_cidade", True, "texto", "Endereço"),
    ("UF", "pessoa.endereco.str_uf", "str_uf", True, "2 letras", "Endereço"),
    (
        "Ponto de referência",
        "pessoa.endereco.str_pontoreferencia",
        "str_pontoreferencia",
        False,
        "texto",
        "Endereço",
    ),
    (
        "Telefone",
        "pessoa.str_telefone",
        "str_telefone",
        False,
        "10 ou 11 dígitos",
        "Contato",
    ),
    (
        "Celular",
        "pessoa.str_telefonecelular",
        "str_telefonecelular",
        True,
        "11 dígitos",
        "Contato",
    ),
    ("E-mail", "pessoa.str_email", "str_email", True, "usuário@domínio", "Contato"),
    (
        "Emergência 1 nome",
        "pessoa.contatos_emergencia.0.str_nome",
        "contatos_emergencia",
        True,
        "texto",
        "Emergência",
    ),
    (
        "Emergência 1 parentesco",
        "pessoa.contatos_emergencia.0.str_parentesco",
        "contatos_emergencia",
        True,
        "texto",
        "Emergência",
    ),
    (
        "Emergência 1 telefone",
        "pessoa.contatos_emergencia.0.str_telefone",
        "contatos_emergencia",
        True,
        "10 ou 11 dígitos",
        "Emergência",
    ),
    (
        "Emergência 2 nome",
        "pessoa.contatos_emergencia.1.str_nome",
        "contatos_emergencia",
        False,
        "texto",
        "Emergência",
    ),
    (
        "Emergência 2 parentesco",
        "pessoa.contatos_emergencia.1.str_parentesco",
        "contatos_emergencia",
        False,
        "texto",
        "Emergência",
    ),
    (
        "Emergência 2 telefone",
        "pessoa.contatos_emergencia.1.str_telefone",
        "contatos_emergencia",
        False,
        "10 ou 11 dígitos",
        "Emergência",
    ),
    ("RG número", "pessoa.rg.numero", "rg_number", False, "texto", "Documentos"),
    ("RG órgão", "pessoa.rg.orgao", "rg_org", False, "texto", "Documentos"),
    (
        "RG emissão",
        "pessoa.rg.emissao",
        "rg_emit_at",
        False,
        "AAAA-MM-DD",
        "Documentos",
    ),
    (
        "Título número",
        "pessoa.titulo.numero",
        "tit_number",
        False,
        "texto",
        "Documentos",
    ),
    ("Título zona", "pessoa.titulo.zone", "tit_zone", False, "texto", "Documentos"),
    (
        "Título seção",
        "pessoa.titulo.secao",
        "tit_section",
        False,
        "texto",
        "Documentos",
    ),
    ("Título cidade", "pessoa.titulo.cidade", "tit_city", False, "texto", "Documentos"),
    ("Título UF", "pessoa.titulo.uf", "tit_uf", False, "2 letras", "Documentos"),
    (
        "Título emissão",
        "pessoa.titulo.emissao",
        "tit_emit_at",
        False,
        "AAAA-MM-DD",
        "Documentos",
    ),
    ("CNH número", "pessoa.cnh.numero", "cnh_number", False, "texto", "Documentos"),
    ("CNH tipo", "pessoa.cnh.type", "cnh_type", False, "texto", "Documentos"),
    (
        "CNH validade",
        "pessoa.cnh.expira",
        "cnh_expire_at",
        False,
        "AAAA-MM-DD",
        "Documentos",
    ),
    ("CNH UF", "pessoa.cnh.uf", "cnh_uf", False, "2 letras", "Documentos"),
    (
        "CNH emissão",
        "pessoa.cnh.emissao",
        "cnh_emit_at",
        False,
        "AAAA-MM-DD",
        "Documentos",
    ),
    ("CTPS número", "pessoa.ctps.numero", "ctps_number", False, "texto", "Documentos"),
    ("CTPS série", "pessoa.ctps.serie", "ctps_serial", False, "texto", "Documentos"),
    ("CTPS UF", "pessoa.ctps.uf", "ctps_uf", False, "2 letras", "Documentos"),
    (
        "PIS/PASEP",
        "pessoa.pis_pasep",
        "nis_pis_pasep",
        False,
        "11 dígitos",
        "Documentos",
    ),
    (
        "Alistamento registro",
        "pessoa.alistamento.registro",
        "alist_reg",
        False,
        "texto",
        "Documentos",
    ),
    (
        "Alistamento observações",
        "pessoa.alistamento.observacoes",
        "alist_obs",
        False,
        "texto",
        "Documentos",
    ),
    (
        "Autoriza coleta (s/n)",
        "bo_authorization",
        "bo_authorization",
        True,
        "s|n",
        "Autorização",
    ),
    ("Banco", "pessoa.bancarios.banco", "banc_banco", False, "texto", "Bancário"),
    ("Agência", "pessoa.bancarios.agencia", "banc_agencia", False, "texto", "Bancário"),
    ("Conta", "pessoa.bancarios.conta", "banc_conta", False, "texto", "Bancário"),
]

READ_FIELDS = """
        str_nome str_nome_social dt_nascimento str_sexo str_tipo_sanguineo str_etnia
        filiacao_pai filiacao_mae op_religiao est_civil str_escolaridade str_escolaridade_status
        pis_pasep str_telefone str_telefonecelular str_email
        naturalidade { cidade uf }
        endereco { str_cep str_endereco str_numero str_complemento str_bairro str_cidade str_uf str_pontoreferencia }
        contatos_emergencia { str_nome str_parentesco str_telefone }
        rg { numero orgao emissao }
        titulo { numero zone secao cidade uf emissao }
        cnh { numero type expira uf emissao }
        ctps { numero serie uf }
        alistamento { registro observacoes }
        bancarios { banco agencia conta }
"""

COLUMNS = ["Matrícula", "Nome curto", "Identificador", "Unidade"]


def dig(row: dict, path: str):
    """Valor em `row` pelo caminho dotted (pessoa.endereco.str_cidade)."""
    current = row
    for part in path.split("."):
        if part.isdigit():
            if not isinstance(current, list) or int(part) >= len(current):
                return None
            current = current[int(part)]
        elif isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def digits(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


def check_value(rule: str, value) -> str | None:
    """Mensagem de erro da regra, ou None quando o valor serve."""
    text = str(value or "").strip()
    if not text:
        return "vazio"
    if rule == "11 dígitos":
        return None if len(digits(text)) == 11 else "celular deve ter 11 dígitos"
    if rule == "10 ou 11 dígitos":
        return (
            None
            if len(digits(text)) in (10, 11)
            else "telefone deve ter 10 ou 11 dígitos"
        )
    if rule == "8 dígitos":
        return None if len(digits(text)) == 8 else "CEP deve ter 8 dígitos"
    if rule == "2 letras":
        return None if len(text) == 2 else "UF deve ter 2 letras"
    if rule == "AAAA-MM-DD":
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return "data inválida"
        return None
    if rule == "AAAA-MM":
        try:
            datetime.strptime(text, "%Y-%m")
        except ValueError:
            return "mês inválido"
        return None
    if rule == "s|n":
        return None if text.lower() in ("s", "n", "sim", "nao", "não") else "use s ou n"
    if rule == "usuário@domínio":
        return (
            None
            if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text)
            else "e-mail inválido"
        )
    return None


def catalog() -> dict:
    return {
        "grupos": sorted({field[5] for field in FIELDS}),
        "campos": [
            {
                "coluna": field[0],
                "api": field[1],
                "user_input": field[2],
                "obrigatorio_na_tela": field[3],
                "regra": field[4],
                "grupo": field[5],
            }
            for field in FIELDS
        ],
        "identificacao_fixa": COLUMNS,
        "observacoes": [
            "CPF, senha, login e foto não entram na planilha.",
            "Colunas sem valor na API são lacunas de preenchimento, não erro.",
            "Consolidação usa UpdateUser; campos ausentes não são apagados.",
        ],
    }


def read_rows(client: SISBOMClient, lotacao: str) -> list[dict]:
    """Efetivo da lotação com os dados pessoais já registrados."""
    query = (
        "query($lot:String){militares(active:true, lotacao:$lot){_id str_matricula str_nomecurto bo_authorization "
        "lotacao{N1 N2 N3 niveis} pessoa{" + READ_FIELDS + "}}}"
    )
    rows = client.raw_query(query, {"lot": lotacao}).get("militares") or []
    if not rows:
        raise RuntimeError("Nenhum militar ativo na lotação informada.")
    return rows


def unit_of(row: dict) -> str:
    lot = row.get("lotacao") or {}
    levels = [str(lot.get(k)) for k in ("N1", "N2", "N3") if lot.get(k)]
    return " / ".join(levels) if levels else str(row.get("_lotacao") or "")


def pending(row: dict) -> list[str]:
    """Colunas sem valor na API (lacunas)."""
    missing = []
    for label, path, _ui, _req, _rule, _group in FIELDS:
        value = dig(row, path)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(label)
    return missing


def sheet_rows(rows: list[dict]) -> list[list]:
    out = []
    for row in rows:
        out.append(
            [
                row.get("str_matricula"),
                row.get("str_nomecurto"),
                row.get("_id"),
                unit_of(row),
            ]
            + [dig(row, field[1]) for field in FIELDS]
        )
    return out


def digest(payload) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()
    ).hexdigest()[:24]


def write_planilha(dest: Path, rows: list[dict]) -> dict:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:  # pragma: no cover - dependência opcional
        raise RuntimeError(
            "Planilha XLSX exige openpyxl: pip install 'sisbom-cli[planilhas]'."
        ) from None

    book = Workbook()
    head = book.active
    head.title = "Coleta"
    header = COLUMNS + [field[0] for field in FIELDS]
    head.append(header)
    fill = PatternFill("solid", fgColor="1F3864")
    for cell in head[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for line in sheet_rows(rows):
        head.append(line)
    head.freeze_panes = "E2"
    head.auto_filter.ref = f"A1:{get_column_letter(len(header))}{head.max_row}"
    for index in range(1, len(header) + 1):
        head.column_dimensions[get_column_letter(index)].width = 18 if index > 4 else 16

    pend = book.create_sheet("Pendências")
    pend.append(["Matrícula", "Nome curto", "Identificador", "Lacunas"])
    for cell in pend[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="C00000")
        cell.font = Font(bold=True, color="FFFFFF")
    for row in rows:
        gaps = pending(row)
        if gaps:
            pend.append(
                [
                    row.get("str_matricula"),
                    row.get("str_nomecurto"),
                    row.get("_id"),
                    ", ".join(gaps),
                ]
            )
    pend.freeze_panes = "A2"

    dicionario = book.create_sheet("Dicionário")
    dicionario.append(
        ["Coluna", "Grupo", "Obrigatória na tela oficial", "Regra", "Origem na API"]
    )
    for cell in dicionario[1]:
        cell.font = Font(bold=True)
    for label, path, _ui, required, rule, group in FIELDS:
        dicionario.append([label, group, "sim" if required else "não", rule, path])

    instrucoes = book.create_sheet("Instruções")
    instrucoes.append(
        ["1. Preencher apenas as colunas com valor em branco da aba Coleta."]
    )
    instrucoes.append(
        ["2. Não alterar Matrícula, Nome curto, Identificador e Unidade."]
    )
    instrucoes.append(
        ["3. Celular com 11 dígitos; telefone e contato de emergência com 10 ou 11."]
    )
    instrucoes.append(
        [
            "4. Devolver o arquivo ao responsável; a consolidação é conferida antes de gravar."
        ]
    )
    instrucoes.append(
        [
            "5. Arquivo com dados pessoais: manter em diretório privado e não enviar por canal aberto."
        ]
    )
    instrucoes.column_dimensions["A"].width = 110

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
    return {"dest": str(dest), "militares": len(rows), "colunas": len(header)}


def read_planilha(path: Path) -> dict:
    try:
        from openpyxl import load_workbook
    except ImportError:  # pragma: no cover
        raise RuntimeError(
            "Planilha XLSX exige openpyxl: pip install 'sisbom-cli[planilhas]'."
        ) from None
    book = load_workbook(path, data_only=True)
    if "Coleta" not in book.sheetnames:
        raise RuntimeError(
            "Aba 'Coleta' ausente; use a planilha gerada por 'ficha planilha'."
        )
    sheet = book["Coleta"]
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        raise RuntimeError("Planilha vazia.")
    header = [str(value or "") for value in rows[0]]
    missing = [name for name in COLUMNS if name not in header]
    if missing:
        raise RuntimeError("Colunas de identificação ausentes: " + ", ".join(missing))
    labels = [field[0] for field in FIELDS]
    absent = [label for label in labels if label not in header]
    if absent:
        raise RuntimeError("Colunas de dados ausentes: " + ", ".join(absent))
    people = []
    for line in rows[1:]:
        if not line or not line[0]:
            continue
        people.append({label: line[index] for index, label in enumerate(header)})
    return {"pessoas": people, "colunas": header}


def collect_changes(people: list[dict], rows: list[dict]) -> list[dict]:
    """Diferenças entre a planilha preenchida e o estado atual da API."""
    by_id = {row.get("_id"): row for row in rows}
    by_matricula = {str(row.get("str_matricula") or ""): row for row in rows}
    changes = []
    for person in people:
        _id = person.get("Identificador")
        current = by_id.get(_id) or by_matricula.get(str(person.get("Matrícula") or ""))
        if not current:
            changes.append(
                {
                    "identificador": _id,
                    "matricula": person.get("Matrícula"),
                    "erro": "militar não localizado",
                }
            )
            continue
        touched = []
        for label, path, ui, _req, rule, _group in FIELDS:
            given = person.get(label)
            if given is None or (isinstance(given, str) and not given.strip()):
                continue
            existing = dig(current, path)
            if str(existing or "").strip() == str(given).strip():
                continue
            problem = check_value(rule, given)
            if problem:
                changes.append(
                    {
                        "identificador": _id,
                        "matricula": person.get("Matrícula"),
                        "campo": label,
                        "erro": f"{rule}: {problem}",
                    }
                )
                continue
            touched.append(
                {"coluna": label, "user_input": ui, "valor": given, "atual": existing}
            )
        if touched:
            changes.append(
                {
                    "identificador": _id,
                    "matricula": person.get("Matrícula"),
                    "nome_curto": person.get("Nome curto"),
                    "campos": touched,
                }
            )
    return changes


USER_INPUT_FIELDS = {
    "_id",
    "str_nome",
    "str_nome_social",
    "dt_nascimento",
    "str_sexo",
    "filiacao_pai",
    "filiacao_mae",
    "naturalidade_uf",
    "naturalidade_cidade",
    "op_religiao",
    "est_civil",
    "str_etnia",
    "str_tipo_sanguineo",
    "str_cep",
    "str_endereco",
    "str_numero",
    "str_complemento",
    "str_bairro",
    "str_cidade",
    "str_uf",
    "str_pontoreferencia",
    "str_telefone",
    "str_telefonecelular",
    "str_email",
    "contatos_emergencia",
    "rg_number",
    "rg_org",
    "rg_emit_at",
    "tit_number",
    "tit_zone",
    "tit_section",
    "tit_city",
    "tit_uf",
    "tit_emit_at",
    "cnh_number",
    "cnh_type",
    "cnh_expire_at",
    "cnh_uf",
    "cnh_emit_at",
    "ctps_number",
    "ctps_serial",
    "ctps_uf",
    "nis_pis_pasep",
    "alist_reg",
    "alist_obs",
    "banc_banco",
    "banc_agencia",
    "banc_conta",
    "str_escolaridade",
    "str_escolaridade_status",
    "bo_authorization",
}


def full_payload(change: dict, current: dict) -> dict:
    """Input do UpdateUser no formato da tela oficial: registro inteiro.

    A mutation substitui o conjunto pessoal; enviar só os campos coletados
    poderia apagar o resto. Por isso o payload parte do estado atual lido na
    API e sobrescreve apenas o que foi coletado.
    """
    pessoa = current.get("pessoa") or {}
    endereco = pessoa.get("endereco") or {}
    naturalidade = pessoa.get("naturalidade") or {}
    rg = pessoa.get("rg") or {}
    titulo = pessoa.get("titulo") or {}
    cnh = pessoa.get("cnh") or {}
    ctps = pessoa.get("ctps") or {}
    alistamento = pessoa.get("alistamento") or {}
    bancarios = pessoa.get("bancarios") or {}

    def value(path):
        found = dig(current, path)
        return found if found is not None else None

    payload = {
        "_id": change["identificador"],
        "str_nome": value("pessoa.str_nome"),
        "str_nome_social": value("pessoa.str_nome_social"),
        "dt_nascimento": value("pessoa.dt_nascimento"),
        "str_sexo": value("pessoa.str_sexo"),
        "filiacao_pai": value("pessoa.filiacao_pai"),
        "filiacao_mae": value("pessoa.filiacao_mae"),
        "naturalidade_uf": naturalidade.get("uf"),
        "naturalidade_cidade": naturalidade.get("cidade"),
        "op_religiao": value("pessoa.op_religiao"),
        "est_civil": value("pessoa.est_civil"),
        "str_etnia": value("pessoa.str_etnia"),
        "str_tipo_sanguineo": value("pessoa.str_tipo_sanguineo"),
        "str_cep": endereco.get("str_cep"),
        "str_endereco": endereco.get("str_endereco"),
        "str_numero": endereco.get("str_numero"),
        "str_complemento": endereco.get("str_complemento"),
        "str_bairro": endereco.get("str_bairro"),
        "str_cidade": endereco.get("str_cidade"),
        "str_uf": endereco.get("str_uf"),
        "str_pontoreferencia": endereco.get("str_pontoreferencia"),
        "str_telefone": value("pessoa.str_telefone"),
        "str_telefonecelular": value("pessoa.str_telefonecelular"),
        "str_email": value("pessoa.str_email"),
        "contatos_emergencia": [
            {
                "str_nome": contact.get("str_nome"),
                "str_parentesco": contact.get("str_parentesco"),
                "str_telefone": digits(contact.get("str_telefone")),
            }
            for contact in (pessoa.get("contatos_emergencia") or [])
        ],
        "rg_number": rg.get("numero"),
        "rg_org": rg.get("orgao"),
        "rg_emit_at": rg.get("emissao"),
        "tit_number": titulo.get("numero"),
        "tit_zone": titulo.get("zone"),
        "tit_section": titulo.get("secao"),
        "tit_city": titulo.get("cidade"),
        "tit_uf": titulo.get("uf"),
        "tit_emit_at": titulo.get("emissao"),
        "cnh_number": cnh.get("numero"),
        "cnh_type": cnh.get("type"),
        "cnh_expire_at": cnh.get("expira"),
        "cnh_uf": cnh.get("uf"),
        "cnh_emit_at": cnh.get("emissao"),
        "ctps_number": ctps.get("numero"),
        "ctps_serial": ctps.get("serie"),
        "ctps_uf": ctps.get("uf"),
        "nis_pis_pasep": value("pessoa.pis_pasep"),
        "alist_reg": alistamento.get("registro"),
        "alist_obs": alistamento.get("observacoes"),
        "banc_banco": bancarios.get("banco"),
        "banc_agencia": bancarios.get("agencia"),
        "banc_conta": bancarios.get("conta"),
        "str_escolaridade": value("pessoa.str_escolaridade"),
        "str_escolaridade_status": value("pessoa.str_escolaridade_status"),
        "bo_authorization": current.get("bo_authorization"),
    }
    for item in change["campos"]:
        if item["user_input"] == "contatos_emergencia":
            continue
        payload[item["user_input"]] = item["valor"]
    contacts = [
        item for item in change["campos"] if item["user_input"] == "contatos_emergencia"
    ]
    if contacts:
        grouped: dict[str, dict[str, str]] = {}
        for item in contacts:
            parts = item["coluna"].split(" ")
            grouped.setdefault(parts[1], {})[parts[2]] = item["valor"]
        existing = payload["contatos_emergencia"]
        for slot, entry in grouped.items():
            index = int(slot) - 1
            while len(existing) <= index:
                existing.append(
                    {"str_nome": None, "str_parentesco": None, "str_telefone": None}
                )
            existing[index] = {
                "str_nome": entry.get("nome"),
                "str_parentesco": entry.get("parentesco"),
                "str_telefone": digits(entry.get("telefone")),
            }
    unknown = set(payload) - USER_INPUT_FIELDS
    if unknown:
        raise RuntimeError("Campo fora do UserInput: " + ", ".join(sorted(unknown)))
    return payload


def build_payload(change: dict, current: dict | None = None) -> dict:
    """Payload do UpdateUser; com `current`, envia o registro inteiro."""
    if current is None:
        current = {}
    return full_payload(change, current)


def apply_change(client: SISBOMClient, change: dict, current: dict) -> dict:
    payload = build_payload(change, current)
    result = (
        client.raw_query(
            "mutation($input:UserInput!){UpdateUser(input:$input){status msg}}",
            {"input": payload},
        ).get("UpdateUser")
        or {}
    )
    if result.get("status") != "success":
        raise RuntimeError(
            f"Falha ao gravar {change.get('matricula')}: {result.get('msg')}"
        )
    fresh = (
        client.raw_query(
            "query($id:ID){m:militar(_id:$id){_id}}",
            {"id": change["identificador"]},
        ).get("militar")
        or {}
    )
    if not fresh.get("_id"):
        raise RuntimeError(f"Gravação não confirmada para {change.get('matricula')}.")
    return {
        "identificador": change["identificador"],
        "status": result.get("status"),
        "confere": True,
    }


@click.group()
def ficha():
    """Ficha de dados pessoais: planilha de coleta e consolidação."""


@ficha.command("campos")
@click.option("--json", "as_json", is_flag=True)
def campos_cmd(as_json):
    """Catálogo de campos, obrigatoriedade e regras."""
    data = catalog()
    if as_json:
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))
        return
    for field in data["campos"]:
        flag = "obrigatório" if field["obrigatorio_na_tela"] else "opcional"
        click.echo(
            f"{field['coluna']:<26} {field['grupo']:<12} {flag:<12} {field['regra']:<18} {field['api']}"
        )


@ficha.command("planilha")
@click.argument("lotacao")
@click.option("--dest", type=click.Path(path_type=Path), required=True)
def planilha_cmd(lotacao, dest):
    """Gerar planilha de coleta da lotação com os valores atuais."""
    with SISBOMClient() as client:
        client.login()
        rows = read_rows(client, lotacao)
    click.echo(json.dumps(write_planilha(dest, rows), ensure_ascii=False))


@ficha.command("conferir")
@click.argument(
    "planilha", type=click.Path(exists=True, dir_okay=False, path_type=Path)
)
@click.option("--lotacao", required=True)
@click.option("--dest", type=click.Path(path_type=Path), required=True)
def conferir_cmd(planilha, lotacao, dest):
    """Comparar a planilha preenchida com a API; gera manifesto de mudanças."""
    with SISBOMClient() as client:
        client.login()
        rows = read_rows(client, lotacao)
    people = read_planilha(planilha)["pessoas"]
    changes = collect_changes(people, rows)
    manifest = {
        "gerado_utc": datetime.now(timezone.utc).isoformat(),
        "lotacao": lotacao,
        "milares": len(rows),
        "alteracoes": changes,
        "previa": digest(changes),
    }
    temp = dest.with_suffix(dest.suffix + ".tmp")
    temp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    temp.chmod(0o600)
    temp.replace(dest)
    divergentes = [c for c in changes if c.get("erro")]
    click.echo(
        json.dumps(
            {
                "dest": str(dest),
                "alteracoes": len([c for c in changes if c.get("campos")]),
                "divergencias": len(divergentes),
                "previa": manifest["previa"],
            },
            ensure_ascii=False,
        )
    )


@ficha.command("aplicar")
@click.argument(
    "manifesto", type=click.Path(exists=True, dir_okay=False, path_type=Path)
)
@click.option("--confirm", help="Hash da prévia; grava no SISBOM.")
def aplicar_cmd(manifesto, confirm):
    """Consolidar no SISBOM os campos coletados, um militar por vez."""
    data = json.loads(manifesto.read_text())
    changes = [c for c in data["alteracoes"] if c.get("campos")]
    divergentes = [c for c in data["alteracoes"] if c.get("erro")]
    if divergentes:
        raise click.ClickException(
            "Divergências impedem a consolidação: "
            + ", ".join(str(d.get("campo")) for d in divergentes)
        )
    if not changes:
        click.echo(json.dumps({"alteracoes": 0}, ensure_ascii=False))
        return
    token = digest(changes)
    if not confirm:
        click.echo(
            json.dumps(
                {
                    "previa": token,
                    "aplicar": "--confirm " + token,
                    "milares": len(changes),
                    "campos": sum(len(c["campos"]) for c in changes),
                },
                ensure_ascii=False,
            )
        )
        return
    if confirm != token:
        raise click.ClickException(
            f"Prévia divergente ou ausente. Hash esperado: {token}"
        )
    raise click.ClickException(
        "Gravação desabilitada até validação oficial de identificação, preservação e releitura dos campos."
    )
