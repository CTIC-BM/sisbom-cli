"""Boletim Interno: consulta de boletins, permissões de lotação e publicação.

Contrato observado nas telas oficiais "Boletim Interno — gestor" e
"admin/boletim-interno":
  - consulta: BoletinsInternos(lotacao, ano, gestor) -> num, date_ref, filename
  - upload: POST {API}/uploads/boletim-interno (multipart: lotacao, num,
    date_ref, arquivo)
  - edição: UpdateBoletimInterno(_id, num, date_ref)
  - exclusão: DeleteBoletimInterno(_id)
  - permissões: BoletimInternoLotacoes -> responsaveis; SetBoletimInternoLotacao
  - download: GET {API}/boletim-interno/{id}/arquivo
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

import click

from .client import SISBOMClient
from .config import API_URL

FIELDS = (
    "_id _lotacao num date_ref filename created_at lotacao_sigla lotacao_nome autor"
)
UPLOAD_PATH = "/uploads/boletim-interno"
DOWNLOAD_PATH = "/boletim-interno/{id}/arquivo"


def contract() -> dict:
    return {
        "consulta": {
            "nome": "BoletinsInternos",
            "argumentos": {"lotacao": "String!", "ano": "Int!", "gestor": "Boolean"},
            "campos": FIELDS.split(),
        },
        "mutacoes": {
            "UpdateBoletimInterno": {
                "argumentos": ["_id: ID!", "num: String!", "date_ref: String!"]
            },
            "DeleteBoletimInterno": {"argumentos": ["_id: ID!"]},
            "SetBoletimInternoLotacao": {
                "argumentos": ["_lotacao: ID!", "ativo: Boolean!"]
            },
        },
        "upload": {
            "url": API_URL + UPLOAD_PATH,
            "multipart": ["lotacao", "num", "date_ref", "arquivo"],
            "arquivo": "PDF",
        },
        "download": {"url": API_URL + DOWNLOAD_PATH},
        "permissoes": {
            "consulta": "BoletimInternoLotacoes",
            "campos": [
                "_id",
                "ref",
                "str_sigla",
                "str_nome",
                "bo_boletim_interno",
                "perfil",
                "responsaveis",
            ],
        },
        "fluxo": [
            "O gestor escolhe lotação habilitada e data de referência.",
            "Numeração e data de referência são obrigatórios; PDF é anexado.",
            "A publicação nasce com status do servidor e fica visível ao gestor.",
            "Edição altera num e date_ref; o arquivo não é trocado por essa rota.",
            "Exclusão é definitiva: manter desabilitada no fluxo automático.",
        ],
    }


def digest(payload) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()
    ).hexdigest()[:24]


@click.group()
def bi():
    """Boletim Interno: consulta e publicação assistida."""


@bi.command("contrato")
@click.option("--json", "as_json", is_flag=True)
def contrato_cmd(as_json):
    """Campos, mutações e endpoints do Boletim Interno."""
    data = contract()
    if as_json:
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))
        return
    click.echo("Consulta: BoletinsInternos(lotacao, ano, gestor)")
    click.echo("Campos: " + ", ".join(data["consulta"]["campos"]))
    for name, spec in data["mutacoes"].items():
        click.echo(f"Mutação: {name}({', '.join(spec['argumentos'])})")
    click.echo(
        "Upload: "
        + data["upload"]["url"]
        + " -> "
        + ", ".join(data["upload"]["multipart"])
    )
    click.echo("Download: " + data["download"]["url"])


@bi.command("lotacoes")
def lotacoes_cmd():
    """Lotações habilitadas a publicar boletim e seus responsáveis."""
    with SISBOMClient() as client:
        client.login()
        rows = client.raw_query(
            "{BoletimInternoLotacoes{_id ref str_sigla str_nome bo_boletim_interno perfil "
            "responsaveis{_id str_nomecurto str_matricula}}}"
        ).get("BoletimInternoLotacoes")
    if rows is None:
        raise click.ClickException(
            "Consulta de permissões sem retorno para esta chave; "
            "perfil de gestor de boletim interno pode ser necessário."
        )
    click.echo(
        json.dumps(
            {"total": len(rows), "registros": rows}, ensure_ascii=False, indent=2
        )
    )


@bi.command("listar")
@click.option("--lotacao", required=True, help="Ref, sigla ou uuid da lotação.")
@click.option("--ano", required=True, type=int)
@click.option(
    "--gestor", is_flag=True, help="Visão de gestor (todos os boletins da lotação)."
)
def listar_cmd(lotacao, ano, gestor):
    """Boletins da lotação no ano informado."""
    with SISBOMClient() as client:
        client.login()
        query = (
            "query($l:String!,$a:Int!,$g:Boolean){BoletinsInternos(lotacao:$l,ano:$a,gestor:$g){"
            + FIELDS
            + "}}"
        )
        rows = client.raw_query(query, {"l": lotacao, "a": ano, "g": gestor}).get(
            "BoletinsInternos"
        )
    if rows is None:
        raise click.ClickException("Consulta sem retorno confirmado.")
    click.echo(
        json.dumps(
            {"total": len(rows), "registros": rows}, ensure_ascii=False, indent=2
        )
    )


@bi.command("publicar")
@click.option("--lotacao", required=True)
@click.option("--num", required=True, help="Numeração do boletim (máx. 60).")
@click.option("--date-ref", required=True, help="Data de referência AAAA-MM-DD.")
@click.option(
    "--arquivo",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
)
@click.option("--confirm", help="Hash da prévia; publica no SISBOM.")
def publicar_cmd(lotacao, num, date_ref, arquivo, confirm):
    """Publicar boletim: PDF, numeração e data de referência."""
    numero = str(num).strip()
    if not numero or len(numero) > 60:
        raise click.ClickException("Numeração obrigatória, até 60 caracteres.")
    try:
        datetime.strptime(date_ref, "%Y-%m-%d")
    except ValueError:
        raise click.ClickException("Data de referência deve ser AAAA-MM-DD.") from None
    content = arquivo.read_bytes()
    if not content.startswith(b"%PDF-"):
        raise click.ClickException("O anexo deve ser PDF.")
    if len(content) > 12 * 1024 * 1024:
        raise click.ClickException("Arquivo acima de 12 MiB.")
    payload = {
        "lotacao": lotacao,
        "num": numero,
        "date_ref": date_ref,
        "arquivo": arquivo.name,
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content),
    }
    token = digest(payload)
    if not confirm:
        click.echo(
            json.dumps(
                {"previa": token, "publicar": "--confirm " + token, **payload},
                ensure_ascii=False,
            )
        )
        return
    if confirm != token:
        raise click.ClickException(f"Prévia divergente. Hash esperado: {token}")
    raise click.ClickException(
        "Upload indisponível nesta versão: confirme o perfil e o canal autorizado com a CTIC."
    )
