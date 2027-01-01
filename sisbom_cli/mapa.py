import hashlib
import json
import re
import click
from types import SimpleNamespace
from datetime import datetime, timedelta
from pathlib import Path

from sisbom_cli.client import SISBOMClient

BASE = "date _lotacao atividade _viatura prefixo odometro date_start time_start date_end time_end bf_cmt str_alteracoes str_alteracoes_vtr"
MEM = "_id str_matricula str_nomecurto index _patente forca_id str_funcao bo_diaria dt_inicio_date dt_inicio_time dt_fim_date dt_fim_time"
GU = "MapaGuarnicao"
IND = "MapaIndividual"
CMT = {"CMT_GU", "SUP_MERGULHO", "CMT_COND_VTR"}
ROLES = CMT | set(["COND_VTR", "PILOTO", "AUX", "GUARDA_VIDAS", "OP", "MERGULHADOR"])


def check(ok, msg):
    if not ok:
        raise click.ClickException(msg)


def norm(s):
    return re.sub("[^A-Z0-9]", "", str(s).upper())


def period(x):
    a, b = [
        datetime.strptime(x["date_" + k] + " " + x["time_" + k], "%Y-%m-%d %H:%M")
        for k in ("start", "end")
    ]
    check(a < b and b - a <= timedelta(days=1), "Intervalo inválido ou superior a 24h")
    return a, b


def mp(x):
    return period(
        dict(
            date_start=x["dt_inicio_date"],
            time_start=x["dt_inicio_time"],
            date_end=x["dt_fim_date"],
            time_end=x["dt_fim_time"],
        )
    )


def digest(x):
    return hashlib.sha256(
        json.dumps(x, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()[:24]


def read(q, kind, rid):
    extra = (
        "status atividade_extra guarnicao{" + MEM + "}" if kind == GU else "bo_diaria"
    )
    x = q(
        "query($id:ID){r:"
        + kind
        + "By(_id:$id){_id updated_at _militar bo_cad "
        + BASE
        + " "
        + extra
        + "}}",
        {"id": rid},
    )["r"]
    check(x and x["_id"] == rid, "ID não localizado")
    return x


def daily(q, day):
    cols = "_id date _lotacao atividade prefixo _viatura date_start time_start date_end time_end "
    res = q(
        "query($d:String){g:MapaGuarnicoes(date:$d){"
        + cols
        + "atividade_extra guarnicao{_id str_funcao bo_diaria dt_inicio_date dt_inicio_time dt_fim_date dt_fim_time}} i:MapaIndividuals(date:$d){"
        + cols
        + "_militar bo_diaria}}",
        {"d": day},
    )
    return res["g"] + res["i"]


@click.command("mapa")
@click.argument(
    "acao",
    type=click.Choice(
        "consultar guarnicao autocadastro individual alteracoes situacao cad".split()
    ),
)
@click.argument("arquivo", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--id", help="Registro existente; omitido para criar.")
@click.option("--individual", is_flag=True, help="Marcação CAD individual.")
@click.option("--confirm", help="Hash da prévia; grava o lançamento oficial.")
def mapa(**kwargs):
    """Mapa de Força via JSON privado. Prévia padrão; veja docs/mapa.md."""
    try:
        with SISBOMClient() as client:
            client.login()
            execute(client, SimpleNamespace(**kwargs))
    except click.ClickException:
        raise
    except Exception as err:
        raise click.ClickException(
            f"Interrompido ({type(err).__name__}). Confira o mapa antes de repetir."
        ) from None


def execute(client, a):
    q = client.raw_query
    check(not a.individual or a.acao == "cad", "--individual somente com cad")
    check(a.id is None or a.id.strip(), "ID vazio")
    act = a.acao
    x = json.loads(a.arquivo.read_text())
    kind = (
        IND
        if act in ("individual", "autocadastro") or (act == "cad" and a.individual)
        else GU
    )
    me = client.me()["_id"]
    old = read(q, kind, a.id) if a.id else None
    issues = []
    check(me, "Sessão sem identificação")
    if old and act != "cad":
        check(not old["bo_cad"], "CAD marcado: editar pela interface oficial")
        if old["bo_cad"] is None:
            print("Aviso: o servidor pode normalizar CAD nulo para falso.")
    if old and act not in ("cad", "situacao", "alteracoes"):
        check(
            not ("prefixo" in x and not x["prefixo"] and old["_viatura"]),
            "Não remova a VTR nesta operação",
        )

    if act == "consultar":
        for r in daily(q, x["date"]):
            if r["_lotacao"] == x["_lotacao"]:
                print(
                    r["_id"],
                    r["date"],
                    r["prefixo"],
                    r["atividade"],
                    r.get("atividade_extra"),
                    r["time_start"],
                    r["time_end"],
                )
        return
    if act in ("alteracoes", "situacao", "cad"):
        check(old, "Exige --id")
        allowed = {
            "alteracoes": ["str_alteracoes", "str_alteracoes_vtr"],
            "situacao": ["status"],
            "cad": ["bo_cad"],
        }[act]
        check(x and set(x) <= set(allowed), "Campos incorretos")
        if act == "alteracoes":
            check(old["prefixo"] or "str_alteracoes_vtr" not in x, "Sem VTR")
            x = {
                k: x.get(k, old[k])
                for k in allowed
                if k == "str_alteracoes" or old["prefixo"]
            }
        if act == "situacao":
            check(
                old["prefixo"] and x["status"] in ("", "inoperante", "baixada"),
                "Situação ou VTR inválida",
            )
        if act == "cad":
            check(type(x["bo_cad"]) is bool, "CAD exige booleano")
            check(
                kind != IND or old["_militar"] == me,
                "CAD individual somente do próprio titular",
            )
            x["_militar"] = me
        x["_id"] = a.id
        print(
            "Registro:",
            old["_lotacao"],
            old["date"],
            old["prefixo"],
            {k: (old[k], x[k]) for k in allowed if k in x},
        )
    else:
        keys = BASE.split() + (["atividade_extra"] if kind == GU else ["bo_diaria"])
        rows = x.pop("equipe", None)
        mat = x.pop("matricula", None)
        check(set(x) <= set(keys) - {"_viatura"}, "Campo desconhecido")
        x = {**({k: old[k] for k in keys} if old else {}), **x}
        x["_id"] = a.id
        x["_militar"] = me
        start, end = period(x)
        check(
            x["date"] == str(start.date()) and x["_lotacao"] and x["atividade"],
            "Dados gerais inválidos",
        )
        print(kind, x["_lotacao"], x["atividade"], x.get("atividade_extra"), start, end)
        if not x.get("bf_cmt"):
            issues.append("BF ausente")
        if kind == GU and x["atividade"] == "EXTRA" and not x.get("atividade_extra"):
            issues.append("operação ausente")
        if x.get("prefixo"):
            vs = [
                v
                for v in q("{FrotasViaturas{_id prefixo ativo operante}}")[
                    "FrotasViaturas"
                ]
                if norm(v["prefixo"]) == norm(x["prefixo"])
                and (
                    str(v["ativo"]) in ("1", "True")
                    or (v["ativo"] is None and str(v["operante"]) in ("1", "True"))
                )
            ]
            check(len(vs) == 1, "VTR ativa não unívoca")
            v = vs[0]
            x.update(_viatura=v["_id"], prefixo=v["prefixo"])
            last = (
                q(
                    "query($v:String){UltimoOdometro(_viatura:$v){odometro}}",
                    {"v": str(v["_id"])},
                )["UltimoOdometro"]
                or {}
            )
            km = str(x.get("odometro"))
            print(v["prefixo"], "último KM", last.get("odometro"), "informado", km)
            if not km.isdecimal() or int(km) < int(last.get("odometro") or 0):
                issues.append("KM inválido ou inferior ao último")
            x["odometro"] = km
        elif kind == GU or x.get("odometro") is not None:
            issues.append("prefixo de VTR ausente")
        ids = set()
        members = []
        previous = {z["_id"]: z for z in old["guarnicao"]} if old and kind == GU else {}
        if kind == GU:
            check(rows and len(rows) >= 2, "Informe equipe completa")
            check(not mat, "Matrícula fora da equipe")
            if me in previous:
                check(previous[me]["str_funcao"] in CMT, "Perfil sem edição da GU")
        else:
            check(
                rows is None and type(x.get("bo_diaria")) is bool,
                "Individual exige DO explícita",
            )
            rows = [{"matricula": mat}] if act == "individual" else []
            check(act != "autocadastro" or not mat, "Autocadastro não recebe matrícula")
        for z in rows:
            m = re.sub(r"\D", "", str(z["matricula"]))
            check(m, "Matrícula ausente")
            u = q(
                "query($m:String){militar(str_matricula:$m){_id str_matricula str_nomecurto index _patente forca_id}}",
                {"m": m},
            )["militar"]
            check(
                u
                and re.sub(r"\D", "", u["str_matricula"]) == m
                and u["_id"] not in ids,
                "Matrícula inválida ou repetida",
            )
            ids.add(u["_id"])
            print(
                u["str_nomecurto"],
                z.get("str_funcao"),
                "DO:",
                z.get("bo_diaria", x.get("bo_diaria")),
            )
            if kind == IND:
                x["_militar"] = u["_id"]
                continue
            check(
                set(z)
                <= set(
                    [
                        "matricula",
                        "str_funcao",
                        "bo_diaria",
                        "dt_inicio_date",
                        "dt_inicio_time",
                        "dt_fim_date",
                        "dt_fim_time",
                    ]
                ),
                "Campo de integrante inválido",
            )
            if z.get("str_funcao") not in ROLES or type(z.get("bo_diaria")) is not bool:
                issues.append("função/DO: " + u["str_nomecurto"])
            z = {k: w for k, w in z.items() if k != "matricula"}
            u = {
                **dict(
                    dt_inicio_date=x["date_start"],
                    dt_inicio_time=x["time_start"],
                    dt_fim_date=x["date_end"],
                    dt_fim_time=x["time_end"],
                ),
                **u,
                **previous.get(u["_id"], {}),
                **z,
            }
            s, e = mp(u)
            check(start <= s < e <= end, "Intervalo de integrante fora do plantão")
            members.append(u)
        if kind == GU:
            if not any(z["str_funcao"] in CMT for z in members):
                issues.append("sem comandante")
            if previous:
                print(
                    "Remoções:",
                    [u["str_nomecurto"] for k, u in previous.items() if k not in ids],
                )
            x["guarnicao"] = json.dumps(members, ensure_ascii=False)
        else:
            ids.add(x["_militar"])
            check(not old or old["_militar"] == x["_militar"], "Titular divergente")
        seen = set()
        count = 0
        for day in sorted({x["date"], str(end.date())}):
            for r in daily(q, day):
                if r["_id"] == a.id or r["_id"] in seen:
                    continue
                seen.add(r["_id"])
                same = r["_lotacao"] == x["_lotacao"]
                overlap = ids & (
                    {z["_id"] for z in r.get("guarnicao") or []} | {r.get("_militar")}
                )
                if not (
                    same
                    or overlap
                    or (x.get("_viatura") and r["_viatura"] == x["_viatura"])
                ):
                    continue
                try:
                    s, e = period(r)
                except (ValueError, TypeError, click.ClickException):
                    issues.append(
                        "intervalo a revisar: " + str((r["prefixo"], r["date"]))
                    )
                    continue
                if s >= end or e <= start:
                    continue
                count += int(same)
                if (
                    overlap
                    or (x.get("_viatura") and r["_viatura"] == x["_viatura"])
                    or (
                        same
                        and x.get("atividade_extra")
                        and norm(x["atividade_extra"]) == norm(r.get("atividade_extra"))
                    )
                ):
                    issues.append(
                        "conflito: "
                        + str(
                            (
                                r["_id"],
                                r["prefixo"],
                                r["atividade"],
                                r.get("atividade_extra"),
                            )
                        )
                    )
        print(
            "Registros simultâneos na unidade:",
            count,
            "| verificados no mapa:",
            len(seen),
        )
    check(not issues, "Pendências: " + "; ".join(issues))
    op = ("Update" if old else "Create") + kind
    token = digest([me, op, old, x])
    print(op, "prévia:", token)
    if not a.confirm:
        return
    check(a.confirm == token, "Prévia divergente")
    check(not old or old == read(q, kind, a.id), "Registro alterado")
    print(
        "Enviando uma vez; em caso de erro, reconciliar antes de repetir.", flush=True
    )
    result = q(
        "mutation($input:"
        + kind
        + "Input){"
        + op
        + "(input:$input){status msg data{_id}}}",
        {"input": x},
    )[op]
    check(result["status"] == "success", "Sem confirmação de sucesso")
    rid = result["data"]["_id"]
    check(not old or rid == a.id, "ID divergente")
    saved = read(q, kind, rid)

    def clean(ms):
        return sorted(
            tuple(
                str(z.get(k))
                for k in [
                    "_id",
                    "str_funcao",
                    "bo_diaria",
                    "dt_inicio_date",
                    "dt_inicio_time",
                    "dt_fim_date",
                    "dt_fim_time",
                ]
            )
            for z in ms
        )

    bad = [
        k for k, v in x.items() if k not in ("_id", "guarnicao") and saved.get(k) != v
    ]
    if "guarnicao" in x and clean(saved["guarnicao"]) != clean(members):
        bad.append("guarnicao")
    if old and act != "cad" and old["bo_cad"] != saved["bo_cad"]:
        print("CAD alterado pelo servidor:", old["bo_cad"], "→", saved["bo_cad"])
        if not (old["bo_cad"] is None and saved["bo_cad"] is False):
            bad.append("bo_cad")
    check(not bad, "Gravado, conferir divergências: " + str(bad))
    print("Verificado:", rid)
