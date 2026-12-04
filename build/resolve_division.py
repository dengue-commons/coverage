#!/usr/bin/env python
"""Resolve a free-text Brazilian `division` value to a macroregion.

Explicit cascade of rules, byte-for-byte the same as the one the analysis uses
(Paper_GAPS/painel/fontes/denominadores/resolve_division.py); only the module
header, the data path and the sample-counting helper differ, so that this copy
runs inside the repository with no absolute paths and no pandas.

    from resolve_division import resolve_division
    resolve_division("SP")            -> "Sudeste"
    resolve_division("Feira de Santana") -> "Nordeste"
    resolve_division("unknown")       -> None
"""
import pathlib
import re, unicodedata
from collections import Counter, OrderedDict

MAPA_LOCAL = str(pathlib.Path(__file__).resolve().parent.parent / "sources" / "division_map_brazil.tsv")

def norm(s):
    s = unicodedata.normalize('NFKD', str(s))
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace("'", " ").replace('"', ' ')
    s = re.sub(r'[^a-z0-9]+', ' ', s).strip()
    return s

UF = {  # sigla -> (nome, macrorregiao)
 'AC':('Acre','Norte'),'AM':('Amazonas','Norte'),'AP':('Amapa','Norte'),'PA':('Para','Norte'),
 'RO':('Rondonia','Norte'),'RR':('Roraima','Norte'),'TO':('Tocantins','Norte'),
 'AL':('Alagoas','Nordeste'),'BA':('Bahia','Nordeste'),'CE':('Ceara','Nordeste'),
 'MA':('Maranhao','Nordeste'),'PB':('Paraiba','Nordeste'),'PE':('Pernambuco','Nordeste'),
 'PI':('Piaui','Nordeste'),'RN':('Rio Grande do Norte','Nordeste'),'SE':('Sergipe','Nordeste'),
 'DF':('Distrito Federal','Centro-Oeste'),'GO':('Goias','Centro-Oeste'),
 'MT':('Mato Grosso','Centro-Oeste'),'MS':('Mato Grosso do Sul','Centro-Oeste'),
 'ES':('Espirito Santo','Sudeste'),'MG':('Minas Gerais','Sudeste'),
 'RJ':('Rio de Janeiro','Sudeste'),'SP':('Sao Paulo','Sudeste'),
 'PR':('Parana','Sul'),'RS':('Rio Grande do Sul','Sul'),'SC':('Santa Catarina','Sul'),
}
SIGLA2REG = {k: v[1] for k, v in UF.items()}
NOME2REG = {norm(v[0]): v[1] for v in UF.values()}
# variantes ortograficas de nome de UF
NOME2REG.update({'para':'Norte','sao paulo':'Sudeste','rio de janeiro':'Sudeste',
                 'espirito santo':'Sudeste','goias':'Centro-Oeste','goiaz':'Centro-Oeste'})

MACRO = {  # nome de macrorregiao, EN e PT
 'north':'Norte','northern':'Norte','norte':'Norte',
 'northeast':'Nordeste','north east':'Nordeste','northeastern':'Nordeste','nordeste':'Nordeste',
 'central west':'Centro-Oeste','centralwest':'Centro-Oeste','center west':'Centro-Oeste',
 'midwest':'Centro-Oeste','centro oeste':'Centro-Oeste','central brazil':'Centro-Oeste',
 'southeast':'Sudeste','south east':'Sudeste','southeastern':'Sudeste','sudeste':'Sudeste',
 'south':'Sul','southern':'Sul','sul':'Sul',
}


# ── Tabela de municipios que MANDAM sobre o token de duas letras (R4) ────────
# Regra do usuario, 04/10/2026: o municipio reconhecivel manda; o token de duas
# letras so decide quando nao ha municipio identificavel ou quando o nome e
# homonimo entre macrorregioes. Motivo concreto: o sufixo "MT" em varios
# registros nao e Mato Grosso, e abreviacao de "metropolitana".
# Esta tabela lista TODOS os casos, entre os 589 valores lidos um a um, em que o
# municipio reconhecido discorda da UF declarada. Nos demais valores municipio e
# token concordam na macrorregiao, entao a precedencia nao muda a resposta.
MUNICIPIO_UF = {
    'autazes': 'AM',             # declarado MT; Autazes e do AM, RM de Manaus
    'boa vista': 'RR',           # declarado MT; MT nao tem municipio Boa Vista
    'campinas': 'SP',            # declarado MT; MT tem Campinapolis, nao Campinas
    'ipixuna': 'AM',             # declarado MT; Ipixuna e AM (e Ipixuna do Para)
    'peri mirim': 'MA',          # declarado MT
    'presidente sarney': 'MA',   # declarado MT
    'sao carlos': 'SP',          # declarado MT; MT nao tem Sao Carlos
    'itabira': 'MG',             # declarado BA
    'querencia do norte': 'PR',  # declarado BA
    'sao vicente': 'SP',         # declarado BA; a BA nao tem Sao Vicente
    'rolandia': 'PR',            # declarado MS
    'arraias': 'TO',             # declarado PE
    'imbituba': 'SC',            # declarado SP
}

# municipios do mapa ja existente
MUNI = {}
for ln in open(MAPA_LOCAL, encoding='utf-8'):
    ln = ln.rstrip('\n')
    if not ln or ln.startswith('#') or ln.startswith('state\t'):
        continue
    k, v = ln.split('\t')[:2]
    MUNI[norm(k)] = v
# municipios resolvidos manualmente nesta rodada (R7)
MUNI_MANUAL = {}

def split_camel(tok):
    # "FeiraDeSantana" -> "Feira De Santana"; nao mexe em tokens ja com espaco
    if ' ' in tok:
        return tok
    return re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', tok)

SIGLA_RE = re.compile(r'^[A-Za-z]{2}$')

def tokens(v):
    """Quebra o valor em tokens por virgula, parenteses, hifen e a palavra 'state'/'BR'."""
    s = re.sub(r'\bstate\b', ',', v, flags=re.I)
    s = s.replace('(', ',').replace(')', ',').replace('-', ',')
    parts = [p.strip() for p in s.split(',')]
    return [p for p in parts if p]

def resolve(v):
    """Retorna (macrorregiao|None, regra, detalhe)."""
    raw = v.strip()
    n = norm(raw)
    if raw in ('?', '') or n == '':
        return None, 'R0_vazio', ''
    if n in MACRO:
        return MACRO[n], 'R1_macrorregiao', raw
    if n in NOME2REG:
        return NOME2REG[n], 'R2_estado', raw
    if SIGLA_RE.match(raw) and raw.upper() in SIGLA2REG:
        return SIGLA2REG[raw.upper()], 'R3_sigla', raw.upper()
    toks = tokens(raw)
    # R4: MUNICIPIO reconhecido manda sobre o token de duas letras
    for t in toks:
        tn = norm(split_camel(t))
        if tn in MUNICIPIO_UF:
            uf = MUNICIPIO_UF[tn]
            return SIGLA2REG[uf], 'R4_municipio', f'{t}={uf}'
    # R5: token que seja sigla ou nome de UF (ou macrorregiao)
    hits = []
    for t in toks:
        tn = norm(t)
        if SIGLA_RE.match(t) and t.upper() in SIGLA2REG:
            hits.append((SIGLA2REG[t.upper()], 'sigla:' + t.upper()))
        elif tn in NOME2REG:
            hits.append((NOME2REG[tn], 'estado:' + t))
        elif tn in MACRO:
            hits.append((MACRO[tn], 'macro:' + t))
    if hits:
        regs = set(h[0] for h in hits)
        regra = 'R5_token_UF' if len(regs) == 1 else 'R5_token_UF_CONFLITO'
        return hits[0][0], regra, '|'.join(h[1] for h in hits)
    # R6: municipio do mapa (valor sem token de UF)
    if n in MUNI:
        return MUNI[n], 'R6_municipio_mapa', raw
    if n in MUNI_MANUAL:
        return MUNI_MANUAL[n], 'R7_manual', raw
    # R7: camelCase, reaplica R2/R3/R6
    for t in toks:
        tn = norm(split_camel(t))
        if tn in NOME2REG:
            return NOME2REG[tn], 'R7_camelcase', t
        if tn in MUNI:
            return MUNI[tn], 'R7_camelcase', t
        if tn in MUNI_MANUAL:
            return MUNI_MANUAL[tn], 'R7_manual', t
    return None, 'SEM_REGRA', raw

def resolve_division(value):
    """Macroregion name in Portuguese, or None when no rule applies."""
    if value is None:
        return None
    return resolve(value)[0]
