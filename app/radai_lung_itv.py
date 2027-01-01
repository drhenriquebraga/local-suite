"""O que já se sabe do nódulo num 4D aberto: onde ele está em cada fase, o nome que se mantém entre elas e o ITV de cada um.

Fica só na memória, enquanto o exame está aberto. Quem grava no disco é radai_lung.exportar.
"""
import base64
import re
import threading
import unicodedata

import numpy as np

import radai_lung as L
import radai_lung_4d as four

NOME_MAXIMO = 9


def nome_no_dicom(nome):
    """O nome sem acento nem espaço. GUARDA: com ITV_ e _ai em volta, só cabem 9 letras nas 16 do DICOM."""
    limpo = unicodedata.normalize("NFKD", str(nome)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", limpo).strip("_")


def _para_a_tela(imagem):
    """O recorte virado para a grade do paciente (x para a esquerda, y para trás, z para cima), um bit por voxel."""
    import SimpleITK as sitk
    imagem = sitk.DICOMOrient(imagem, "LPS")
    a = sitk.GetArrayFromImage(imagem) > 0
    return {"de_mm": [round(v, 3) for v in imagem.GetOrigin()], "passo_mm": [round(v, 4) for v in imagem.GetSpacing()],
            "forma": list(a.shape), "bits": base64.b64encode(np.packbits(a, axis=2)).decode()}



FORA = (("nao_procuradas", "Não procuradas: %s."), ("falharam", "A busca falhou: %s."), ("com_defeito", "Com defeito na série: %s."),
        ("desmarcadas", "Desmarcadas: %s."), ("sem_contorno", "Sem contorno: %s."))
VIZINHA_MM = 5.0


class Resultado:
    def __init__(self, series):
        """series: todas as fases do estudo, na ordem da respiração, também as que têm defeito."""
        self.series = {s["_lung_id"]: s for s in series}
        self.ordem = list(self.series)
        self.fases, self.nomes, self.itvs, self.revisao, self.gravada = {}, {}, {}, 0, 0
        self._dono, self._manuais, self._aceitos, self._nomeados, self._nodulos, self._vizinhos = {}, {}, {}, set(), [], []
        self._refazer_itv = False
        self._trava = threading.RLock()

    def receber(self, id_, fase):
        with self._trava:
            for mapa in (self._dono, self._manuais, self._aceitos):
                for chave in [k for k in mapa if k[0] == id_]:
                    del mapa[chave]
            self.fases[id_] = fase
            # GUARDA: o ITV vale para as fases que existiam quando foi montado. Fase nova pode aumentá-lo.
            self._refazer_itv |= bool(self.itvs)
            self.itvs = {}
            self._identificar()

    def vizinhos(self, pecas):
        """O nódulo contornado numa série que não é fase (média ou tórax completo) empresta o nome ao mais próximo."""
        with self._trava:
            self._vizinhos = [(p["nome"], p["centro"]) for p in pecas]
            self._identificar()

    def _pecas(self):
        for i, id_ in enumerate(self.ordem):
            for p in (self.fases.get(id_) or {}).get("pecas", ()):
                yield i, id_, p

    def _da_fase(self, id_):
        """{fase: [marcas]} de um nódulo. Um contorno partido tem mais de uma marca na mesma fase."""
        fora = {}
        for _, f, p in self._pecas():
            if self._dono[f, p["componente"]] == id_:
                fora.setdefault(f, []).append(p)
        return fora

    def _identificar(self):
        pecas, lugar = {}, {id_: i for i, id_ in enumerate(self.ordem)}
        for i, _, p in self._pecas():
            pecas.setdefault(i, []).append((p["componente"], p["centro"], p["volume_mm3"], p.get("grupo", "s%d" % p["componente"])))
        # GUARDA: só é travado o que a pessoa escolheu ou manteve ao corrigir. O resto se refaz com todas as fases; a ordem em que elas chegam não pode mudar o resultado.
        dono, self._nodulos = four.identificar(
            pecas, len(self.ordem), associacoes={"%d:%d" % (lugar[f], c): v for (f, c), v in {**self._aceitos, **self._manuais}.items()},
            aceitos={(lugar[f], c) for f, c in set(self._aceitos) - set(self._manuais)},
            anteriores={(lugar[f], c): v for (f, c), v in self._dono.items()})
        antes, self._dono = self._dono, {(self.ordem[i], c): v for (i, c), v in dono.items()}
        for id_ in [k for k in self.itvs if {c for c, v in antes.items() if v == k} != {c for c, v in self._dono.items() if v == k}]:
            del self.itvs[id_]
            self._refazer_itv = True
        vivos = {n["id"] for n in self._nodulos}
        self.nomes = {k: v for k, v in self.nomes.items() if k in vivos}
        self._nomeados &= vivos
        for i, id_, p in self._pecas():
            quem = self._dono[id_, p["componente"]]
            if quem and p.get("nome"):
                self._sugerir(quem, p["nome"])
        for nome, centro in self._vizinhos:
            longe = {n["id"]: min(np.linalg.norm(np.subtract(f["centro_lps_mm"], centro)) for f in n["fases"] if f) for n in self._nodulos}
            if longe and min(longe.values()) <= 30:
                self._sugerir(min(longe, key=longe.get), nome)
        self.revisao += 1

    def _sugerir(self, id_, nome):
        nome = nome_no_dicom(re.sub(r"_ai$", "", nome, flags=re.I))[:NOME_MAXIMO].strip("_")

        if nome and id_ not in self.nomes and not re.match(r"lung_?nod", nome, re.I) and nome.upper() not in {self._dicom(k).upper() for k in self.nomes}:
            self.nomes[id_] = nome

    def _dicom(self, id_):
        return nome_no_dicom(self.nomes.get(id_) or "Nodulo_%d" % int(id_[1:]))

    def _conferir(self, id_):
        if id_ not in {n["id"] for n in self._nodulos}:
            raise L.Explicado("Este nódulo não está mais na lista. Abra a lista de novo.")

    def nomear(self, id_, nome):
        with self._trava:
            self._conferir(id_)
            nome = " ".join(str(nome).split())
            limpo = nome_no_dicom(nome)
            if not limpo or max(len(limpo), len(nome)) > NOME_MAXIMO:
                raise L.Explicado("Use um nome de 1 a %s letras ou números.", NOME_MAXIMO)
            if limpo.upper() in {self._dicom(n["id"]).upper() for n in self._nodulos if n["id"] != id_}:
                raise L.Explicado("Outro nódulo já tem o nome %s. Escolha outro.", nome)
            self.nomes[id_] = nome
            self._nomeados.add(id_)
            self.revisao += 1

    def associar(self, fase, componente, destino, em_diante=False, trocar=False):
        """Diz que esta marca é do nódulo destino ('N001'), de um nódulo novo ('novo') ou de nenhum ('').

        Se o destino já tem marca na mesma fase, as duas ficam juntas; com trocar, elas trocam de dono. em_diante repete nas fases seguintes.
        """
        with self._trava:
            origem = self._dono.get((fase, componente))
            if origem is None:
                raise L.Explicado("Este nódulo não está mais na lista. Abra a lista de novo.")
            if destino == "novo":
                usados = {n["id"] for n in self._nodulos}
                destino = next(k for k in ("N%03d" % i for i in range(1, 1000)) if k not in usados)
            elif destino:
                self._conferir(destino)
            if destino == origem:
                return
            novos, daqui = {}, self.ordem[self.ordem.index(fase):] if em_diante and origem else [fase]
            for f in daqui:
                deste = [k for k in self._dono if k[0] == f]
                movidas = [k for k in deste if (k == (fase, componente) if f == fase else self._dono[k] == origem)]
                novos.update((k, destino) for k in movidas)
                if destino and movidas:
                    novos.update((k, origem if trocar else destino) for k in deste if self._dono[k] == destino)
            # GUARDA: a correção vale para o que a pessoa tinha à vista. Sem prender as outras fases, a suíte refaz a ligação delas e desfaz a troca.
            self._aceitos.update((k, v) for k, v in self._dono.items() if v and v in (origem, destino))
            self._manuais.update(novos)
            self._identificar()

    def _avisos_do_itv(self, id_, por_fase, alvo, info, margem_mm):
        """O que a pessoa tem de conferir antes de gravar: [frase, valores]."""
        rotulos = lambda ids: ", ".join(four.rotulo_da_fase(self.series[f]) for f in self.ordem if f in ids)
        avisos = [["A margem não coube no exame: faltam %s mm no sentido %s.", ["%g" % mm, para]] for para, mm in info["cortada"]]
        maior = max(sum(p["volume_mm3"] for p in ps) for ps in por_fase.values())
        if info["uniao_mm3"] < .97 * maior:
            avisos.append(["Sem margem, o ITV (%s mL) saiu menor que o nódulo na maior fase (%s mL). Escolha uma série de referência de cortes mais finos.",
                           ["%.1f" % (info["uniao_mm3"] / 1000), "%.1f" % (maior / 1000)]])
        else:
            passo = float(np.median([self.series[f].get("passo_mm") or 0 for f in por_fase]))
            if passo and (alvo.get("passo_mm") or 0) > 1.3 * passo:
                avisos.append(["A série de referência tem cortes de %s mm e as fases, de %s mm. O contorno do ITV fica mais grosseiro.",
                               ["%g" % alvo["passo_mm"], "%g" % passo]])
        na_ponta = [f for f, ps in por_fase.items() if any(p.get("na_ponta") for p in ps)]
        if na_ponta:
            avisos.append(["O contorno toca o primeiro ou o último corte em %s. O nódulo pode estar cortado ali.", [rotulos(na_ponta)]])
        perto = {f for _, f, p in self._pecas() if f in por_fase and self._dono[f, p["componente"]] != id_
                 and any(four.folga_mm(p["imagem"], q["imagem"]) <= VIZINHA_MM for q in por_fase[f])}
        if perto:
            avisos.append(["Há outra marca a menos de %s mm deste nódulo, fora desta soma, em %s. Confira se é parte dele.",
                           ["%g" % VIZINHA_MM, rotulos(perto)]])
        duvida = set(self._duvidas(id_)) & set(por_fase)
        if duvida:
            avisos.append(["A ligação entre as fases não é segura em %s. Confira se é o mesmo nódulo.", [rotulos(duvida)]])
        return avisos

    def _duvidas(self, id_):
        return [self.ordem[f["fase"]] for n in self._nodulos if n["id"] == id_ for f in n["fases"] if f and f["duvida"]]

    def montar(self, id_, fases, margem_mm, alvo):
        """União das fases escolhidas, na grade da série alvo. As que ficam de fora saem listadas, com o motivo."""
        with self._trava:
            self._conferir(id_)
            margem_mm = float(margem_mm or 0)
            if not 0 <= margem_mm <= 30:
                raise L.Explicado("A margem vai de 0 a 30 mm.")
            if not alvo.get("regular"):
                raise L.Explicado("Faltam cortes na série de referência. Escolha outra para gravar o ITV.")
            por_fase = {f: ps for f, ps in self._da_fase(id_).items() if f in fases}
            if not por_fase:
                raise L.Explicado("Este nódulo não tem contorno nas fases marcadas. Marque ao menos uma fase em que ele aparece.")
            if any(self.series[f]["referencial"] != alvo["referencial"] for f in por_fase):
                raise L.Explicado("%s tem outra referência espacial, e o contorno sairia deslocado. "
                                  "Escolha a média ou uma fase deste 4D como referência.", alvo.get("desc") or "")
            grade = L.grade_da_serie(alvo)
            mask, recorte, info = four.montar_itv([p["imagem"] for ps in por_fase.values() for p in ps], grade, margem_mm)
            fora = {k: [] for k, _ in FORA}
            for f in self.ordem:
                if f not in por_fase:
                    achado = self.fases.get(f)
                    fora["com_defeito" if self.series[f].get("problema") else "desmarcadas" if f not in fases else "nao_procuradas" if achado is None
                         else "falharam" if achado["estado"] == "falha" else "sem_contorno"].append(f)
            centros = {f["fase"]: f["centro_lps_mm"] for n in self._nodulos if n["id"] == id_ for f in n["fases"] if f}
            centros = np.array([centros[self.ordem.index(f)] for f in por_fase])

            self.itvs = {k: v for k, v in self.itvs.items() if v["alvo"] is alvo}
            self._refazer_itv = False
            self.itvs[id_] = {
                "alvo": alvo, "grade": grade, "mask": mask, "recorte": recorte, "partes": info["partes"], "margem_mm": margem_mm,
                "fases": [f for f in self.ordem if f in por_fase], "fora": fora, "avisos": self._avisos_do_itv(id_, por_fase, alvo, info, margem_mm),
                "volume_mm3": float(np.count_nonzero(mask._sub) * np.prod(grade["spacing_xyz"])),
                "amplitude_mm": [round(float(v), 2) for v in np.ptp(centros, axis=0)]}
            self.revisao += 1

    def entrega(self, com_as_fases=False):
        """O que vai ao RTSTRUCT: (série, grade, máscaras, textos, cores)."""
        with self._trava:
            if not self.itvs:
                raise L.Explicado("Monte o ITV de ao menos um nódulo antes de gravar.")
            masks, textos, cores = {}, {}, {}
            rotulos = lambda ids: ", ".join(four.rotulo_da_fase(self.series[f]) for f in ids)
            for id_, itv in self.itvs.items():
                nome = self._dicom(id_)
                masks["ITV_" + nome] = itv["mask"]
                textos["ITV_" + nome] = " ".join(
                    ["União de %d de %d fases: %s." % (len(itv["fases"]), len(self.ordem), rotulos(itv["fases"]))]
                    + [frase % rotulos(itv["fora"][k]) for k, frase in FORA if itv["fora"][k]]
                    + ["Margem: %g mm. Rascunho para revisão médica." % itv["margem_mm"]])
                cores["ITV_" + nome] = four.cor_do_nodulo(id_)
                for f, ps in self._da_fase(id_).items() if com_as_fases else ():
                    if f in itv["fases"]:
                        s = self.series[f]
                        # GUARDA: com _ai no fim, sobram 13 letras nas 16 do DICOM. O nome encurta pelo meio, para o número do fim não se perder.
                        prefixo = "F%02.0f%s_" % (s["fase_respiratoria"], {"in": "I", "ex": "E"}.get(s.get("sentido"), ""))
                        cabe, curto = 13 - len(prefixo), nome
                        if len(curto) > cabe:
                            curto = curto.replace("_", "")
                            curto = curto if len(curto) <= cabe else curto[:cabe - 2] + curto[-2:]
                        chave = prefixo + curto
                        for i in range(2, 99):
                            if chave not in masks:
                                break
                            chave = prefixo + curto[:cabe - len(str(i))] + str(i)
                        masks[chave] = four.montar_itv([p["imagem"] for p in ps], itv["grade"])[0]
                        textos[chave] = "Contorno da fase %s. Rascunho para revisão médica." % rotulos([f])
                        cores[chave] = four.cor_do_nodulo(id_)
            return itv["alvo"], itv["grade"], masks, textos, cores

    def pendente(self):
        """Há nome, ligação ou ITV que ainda não está em arquivo nenhum."""
        with self._trava:
            return self.revisao != self.gravada and bool(self.itvs or self._manuais or self._nomeados)

    def resumo(self):
        with self._trava:
            return {
                "revisao": self.revisao, "pendente": self.pendente(), "refazer_itv": self._refazer_itv,
                "fases": {f: {"estado": r["estado"], "motivo": r["motivo"], "pulmoes": r["pulmoes"] is not None,
                              "sem_arquivo": bool(r.get("sem_arquivo")), "pecas": [
                    dict(_para_a_tela(p["imagem"]), componente=p["componente"], centro=[round(v, 2) for v in p["centro"]],
                         volume_ml=round(p["volume_mm3"] / 1000, 3), nodulo=self._dono[f, p["componente"]]) for p in r["pecas"]]}
                    for f, r in self.fases.items()},
                "nodulos": [{"id": n["id"], "nome": self.nomes.get(n["id"]), "cor": four.cor_do_nodulo(n["id"]),
                             "fases": [self.ordem[i] for i in n["contribuintes"]], "duvidas": self._duvidas(n["id"])} for n in self._nodulos],
                "itvs": [dict(_para_a_tela(v["recorte"]), nodulo=k, alvo=v["alvo"]["_lung_id"], fases=v["fases"], fora=v["fora"],
                              total=len(self.ordem), avisos=v["avisos"], margem_mm=v["margem_mm"], volume_ml=round(v["volume_mm3"] / 1000, 3),
                              amplitude_mm=v["amplitude_mm"], partes=v["partes"]) for k, v in self.itvs.items()]}

    def malhas(self, fase=None, itv=None):
        """As superfícies de uma fase, ou do ITV de um nódulo, em mm do paciente."""
        with self._trava:
            r = self.fases.get(fase) or {}
            pecas, pulmoes = list(r.get("pecas", ())), r.get("pulmoes")
            if itv is not None:
                self._conferir(itv)
                pecas = [{"componente": itv, "imagem": self.itvs[itv]["recorte"]}] if itv in self.itvs else []
        fora = [("pulmoes", *four.malha_dos_pulmoes(pulmoes))] if pulmoes else []
        fora += [(p["componente"], *four.malha(p["imagem"])) for p in pecas]
        return [{"peca": k, "vertices": np.round(v, 2).tolist(), "faces": f.tolist()} for k, v, f in fora if len(f)]
