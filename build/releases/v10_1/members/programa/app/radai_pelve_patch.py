"""Reconstrução local, em pasta vazia, a partir das fontes dos autores."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile

RECEITA = Path(__file__).resolve().parent / "data" / "pelve-fontes.json"
NOME = "LOCAL_SUITE_PELVE_C19.zip"
ZIPS = {"Choi": 2297389243, "cervix": 2290718706}
LIMITE = 1350 * 1024**2
BLOCO = 1024**2


def catalogo():
    return json.loads(RECEITA.read_text(encoding="utf-8"))


def _host(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or u.port not in (None,443) or u.username or u.password:
        raise ValueError("Endereço inválido para os pesos.")
    if not any(u.hostname == n or (u.hostname or "").endswith("." + n) for n in
               ("zenodo.org","huggingface.co","hf.co","drive.usercontent.google.com","googleusercontent.com")):
        raise ValueError("Redirecionamento fora da fonte dos autores.")
    return u.hostname


class Redirecionamento(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _host(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def _abrir(url, faixa=None):
    _host(url)
    headers = {"User-Agent":"Local-Suite/9.7", "Accept-Encoding":"identity"}
    if faixa:
        headers["Range"] = "bytes=%d-%d" % faixa
    req = urllib.request.Request(url,headers=headers)
    resposta = urllib.request.build_opener(Redirecionamento).open(req,timeout=90)
    if "html" in resposta.headers.get("Content-Type","").lower():
        resposta.close()
        raise ValueError("A fonte solicitou confirmação. Use os arquivos originais na pasta local.")
    return resposta


class Remoto(io.RawIOBase):
    """Lê apenas os membros necessários do depósito com HTTP Range."""
    def __init__(self, url, tamanho):
        self.url, self.total, self.pos = url, tamanho, 0
        self.buf = b""
        self.base = 0

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = [0,self.pos,self.total][whence] + offset
        if self.pos < 0:
            raise ValueError("Posição inválida.")
        return self.pos

    def read(self, n=-1):
        n = min(self.total-self.pos, self.total if n < 0 else n)
        if n <= 0:
            return b""
        if n > 16*BLOCO:
            raise ValueError("Índice remoto fora do limite.")
        if self.pos < self.base or self.pos+n > self.base+len(self.buf):
            end = min(self.total,self.pos+max(n,8*BLOCO))-1
            for tentativa in range(3):
                try:
                    with _abrir(self.url,(self.pos,end)) as res:
                        expected = f"bytes {self.pos}-{end}/{self.total}"
                        if res.status != 206 or res.headers.get("Content-Range") != expected:
                            raise ValueError("O depósito não entregou a faixa solicitada.")
                        buf = res.read(end-self.pos+2)
                        if len(buf) != end-self.pos+1:
                            raise OSError("Transferência incompleta.")
                        self.base,self.buf = self.pos,buf
                        break
                except OSError:
                    if tentativa == 2:
                        raise
                    time.sleep(2**tentativa)
        i=self.pos-self.base
        self.pos+=n
        return self.buf[i:i+n]


def _copiar(src, dest, tam, sha, progresso=None):
    h=hashlib.sha256()
    total=tam
    proxima=8*BLOCO
    while tam:
        bloco=src.read(min(BLOCO,tam))
        if not bloco:
            raise ValueError("Arquivo incompleto.")
        h.update(bloco)
        if dest is not None:
            dest.write(bloco)
        tam-=len(bloco)
        if progresso and total-tam>=proxima:
            progresso(f"  {100*(total-tam)/total:.0f}%   {(total-tam)/1e6:.1f} / {total/1e6:.1f} MB")
            proxima+=8*BLOCO
    if src.read(1) or h.hexdigest()!=sha:
        raise ValueError("Tamanho ou SHA-256 incorreto.")


def _verificado(path, tam, sha):
    if path.is_symlink() or not path.is_file() or path.stat().st_size!=tam:
        return False
    with path.open("rb") as f:
        try:
            _copiar(f,None,tam,sha)
        except ValueError:
            return False
    return True


def _obter(nome, info, destino, local, rede, arquivos, log):
    tam,sha,url=info
    pasta,arquivo=nome.split("/")
    if local:
        for p in (local/nome,local/pasta/"fold_0"/arquivo,local/arquivo):
            if p.is_file() and p.stat().st_size==tam:
                with p.open("rb") as f:
                    _copiar(f,destino,tam,sha,log)
                return
    if pasta in ZIPS:
        if pasta not in arquivos:
            ziplocal=local/Path(urllib.parse.urlsplit(url).path).name if local else None
            if ziplocal and ziplocal.is_file():
                arquivos[pasta]=zipfile.ZipFile(ziplocal)
            elif rede:
                arquivos[pasta]=zipfile.ZipFile(Remoto(url,ZIPS[pasta]))
            else:
                raise ValueError("Arquivo de origem ausente.")
        z=arquivos[pasta]
        membro=("fold_0/"+arquivo if pasta=="Choi" else
                "Dataset001_preARCOL/nnUNetTrainer__nnUNetPlans__3d_fullres/"+
                ("fold_0/" if arquivo.endswith(".pth") else "")+arquivo)
        candidatos=[i for i in z.infolist() if i.file_size==tam and i.filename==membro]
        if len(candidatos)!=1:
            raise ValueError("Membro do fold 0 ausente ou ambíguo.")
        with z.open(candidatos[0]) as f:
            _copiar(f,destino,tam,sha,log)
    elif rede:
        with _abrir(url) as f:
            _copiar(f,destino,tam,sha,log)
    else:
        raise ValueError("Arquivo de origem ausente.")


def conferir(pacote, pasta=None):
    fontes=catalogo()
    with zipfile.ZipFile(pacote) as z:
        if len(z.infolist())!=len(fontes) or set(z.namelist())!=set(fontes):
            raise ValueError("O conteúdo não corresponde ao patch C19.")
        for nome,(tam,sha,_) in fontes.items():
            info=z.getinfo(nome)
            if info.file_size!=tam or info.flag_bits&1 or info.compress_type!=zipfile.ZIP_STORED:
                raise ValueError("Membro inválido no patch C19.")
            with z.open(info) as f:
                if pasta is None:
                    _copiar(f,None,tam,sha)
                else:
                    alvo=pasta/nome
                    alvo.parent.mkdir(exist_ok=True)
                    with alvo.open("xb") as dst:
                        _copiar(f,dst,tam,sha)


def montar(saida, local=None, rede=False, log=print):
    fontes=catalogo()
    saida=Path(saida).resolve()
    local=Path(local).resolve(strict=True) if local else None
    saida.mkdir(parents=True,exist_ok=True)
    final=saida/NOME
    if final.exists():
        conferir(final)
        return final
    cache=saida/".pelve-c19"
    if cache.resolve()!=cache or cache.is_symlink():
        raise ValueError("Pasta de preparo inválida.")
    cache.mkdir(exist_ok=True)
    if shutil.disk_usage(saida).free<sum(t[0] for t in fontes.values())*2+32*BLOCO:
        raise ValueError("Reserve 2,6 GB para preparar o patch.")
    abertos={}
    try:
        with tempfile.TemporaryDirectory(dir=saida,prefix=".pelve-") as tmp:
            zipado=Path(tmp)/NOME
            with zipfile.ZipFile(zipado,"x",zipfile.ZIP_STORED) as z:
                for i,(nome,info) in enumerate(fontes.items(),1):
                    tam,sha,_=info
                    obj=cache/sha
                    log(f"{i}/{len(fontes)}   {nome}   {tam/1e6:.2f} MB")
                    if not _verificado(obj,tam,sha):
                        partial=Path(tmp)/sha
                        try:
                            with partial.open("xb") as f:
                                _obter(nome,info,f,local,rede,abertos,log)
                        except Exception as e:
                            motivo=str(e) if type(e) is ValueError else "Falha na leitura. Confira a conexão ou a pasta de origem."
                            raise ValueError(nome+" · "+motivo+" Retome com a mesma pasta de saída.") from e
                        os.replace(partial,obj)
                    z.write(obj,nome)
            log("Conferindo todos os arquivos do ZIP por SHA-256…")
            conferir(zipado)
            if final.exists():
                raise FileExistsError(final)
            zipado.rename(final)
    finally:
        for z in abertos.values():
            z.close()
    for _,sha,_ in fontes.values():
        (cache/sha).unlink(missing_ok=True)
    try:
        cache.rmdir()
    except OSError:
        pass
    return final


def compativel(estacao):
    import radai_install_profile
    import radai_pacote
    versao=radai_pacote.ler(estacao).get("version","")
    return bool(radai_install_profile.completo(estacao) and versao and
                tuple(map(int,versao.split("."))) >= (9,0))


def instalar(pacote, estacao):
    raiz=Path(estacao).resolve(strict=True)
    pasta=raiz/"modelos"/"pelve_c19"
    if pasta.resolve()!=pasta or pasta.is_symlink():
        raise ValueError("Destino inválido para o patch.")
    pasta.parent.mkdir(exist_ok=True)
    if shutil.disk_usage(raiz).free<sum(t[0] for t in catalogo().values())+32*BLOCO:
        raise ValueError("Espaço insuficiente para o patch.")
    with tempfile.TemporaryDirectory(dir=pasta.parent,prefix=".pelve-") as tmp:
        novo=Path(tmp)/"pesos"
        novo.mkdir()
        conferir(pacote,novo)
        if not pasta.exists():
            novo.rename(pasta)
            return pasta

        for nome,(tam,sha,_) in catalogo().items():
            if not _verificado(pasta/nome,tam,sha):
                (pasta/nome).parent.mkdir(exist_ok=True)
                os.replace(novo/nome,pasta/nome)
    return pasta


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8",line_buffering=True)
    p=argparse.ArgumentParser(description="Reconstruir o patch para uso local, sem redistribuição.")
    p.add_argument("--saida",type=Path,required=True)
    p.add_argument("--origem",type=Path)
    p.add_argument("--rede",action="store_true")
    args=p.parse_args()
    try:
        print(montar(args.saida,args.origem,args.rede))
    except (OSError,ValueError,zipfile.BadZipFile) as e:
        print(str(e))
        raise SystemExit(2)
