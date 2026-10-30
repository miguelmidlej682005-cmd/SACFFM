"""
make_assets.py - gera as imagens do executavel e do instalador.

    python make_assets.py [--lpp caminho/logo_LPP.png] [--saida build_assets]

Saidas (na pasta --saida):
    splash.png          tela de carregamento do PyInstaller (720 x 400)
    banner_lpp.png      banner do guia de inicio (copiar para ProjetoMulticamadaV2/gui)
    sacffm.ico          icone do programa (16 a 256 px)
    wizard_grande*.bmp  imagem lateral do instalador Inno Setup (100% e 200%)
    wizard_pequena*.bmp icone do canto do instalador (100% e 200%)

Se --lpp nao for passado, procura assets/logo_LPP.png; sem ele, o rodape
mostra so a logo do ITA e o nome do laboratorio por extenso.
"""

import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
AZUL = (31, 58, 95)        # #1F3A5F, azul do LPP (o mesmo da ajuda e do guia)
AZUL_CLARO = (40, 86, 140)
BRANCO = (255, 255, 255)
CINZA = (90, 104, 122)
ESPECTRO = [(220, 40, 40), (245, 150, 30), (240, 220, 40),
            (60, 190, 80), (50, 120, 230), (120, 60, 200)]


def fonte(tamanho, negrito=False):
    nomes = (['segoeuib.ttf', 'Inter-Bold.otf', 'DejaVuSans-Bold.ttf', 'arialbd.ttf']
             if negrito else
             ['segoeui.ttf', 'Inter-Regular.otf', 'DejaVuSans.ttf', 'arial.ttf'])
    pastas = [os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts'),
              '/usr/share/fonts/opentype/inter', '/usr/share/fonts/truetype/dejavu']
    for n in nomes:
        for p in pastas:
            c = os.path.join(p, n)
            if os.path.exists(c):
                return ImageFont.truetype(c, tamanho)
    return ImageFont.load_default()


def prisma(draw, cx, cy, h, contorno=BRANCO, largura=3, raio_esp=None):
    """Prisma com um feixe branco entrando e o espectro saindo."""
    meia = h * 0.58
    topo = (cx, cy - h / 2)
    esq = (cx - meia, cy + h / 2)
    dir_ = (cx + meia, cy + h / 2)
    entrada = (cx - meia * 0.52, cy + h * 0.02)
    draw.line([(cx - h * 1.05, cy + h * 0.30), entrada], fill=BRANCO, width=largura)
    saida_x = cx + meia * 0.50
    raio_esp = raio_esp or h * 1.0
    n = len(ESPECTRO)
    for i, cor in enumerate(ESPECTRO):
        y0 = cy - h * 0.06 + i * h * 0.035
        y1 = cy - h * 0.18 + i * h * 0.11
        draw.polygon([entrada, (saida_x, y0), (saida_x + raio_esp, y1),
                      (saida_x + raio_esp, y1 + h * 0.11)], fill=cor)
    draw.polygon([topo, esq, dir_], fill=(205, 226, 240, 60))
    draw.line([topo, esq, dir_, topo], fill=contorno, width=largura, joint='curve')


def cabe(img, larg, alt):
    img = img.copy()
    img.thumbnail((larg, alt), Image.LANCZOS)
    return img


def splash(logo_ita, logo_lpp, destino):
    W, H, RODAPE = 720, 400, 96
    im = Image.new('RGB', (W, H), AZUL)
    d = ImageDraw.Draw(im, 'RGBA')
    # leve gradiente vertical
    for y in range(H - RODAPE):
        t = y / (H - RODAPE)
        cor = tuple(int(AZUL[i] * (1 - t) + AZUL_CLARO[i] * t * 0.6 + AZUL[i] * t * 0.4)
                    for i in range(3))
        d.line([(0, y), (W, y)], fill=cor)
    prisma(d, 120, 152, 116, largura=4, raio_esp=105)
    d.text((300, 92), 'SACFFM', font=fonte(64, True), fill=BRANCO)
    d.text((302, 168), 'Software de Análise e Caracterização',
           font=fonte(19), fill=(220, 230, 242))
    d.text((302, 194), 'de Filmes Finos Multicamadas',
           font=fonte(19), fill=(220, 230, 242))
    # rodape branco com as logos
    d.rectangle([0, H - RODAPE, W, H], fill=BRANCO)
    x = 24
    for logo in (logo_ita, logo_lpp):
        if logo is None:
            continue
        l = cabe(logo, 170, RODAPE - 28)
        im.paste(l, (x, H - RODAPE + (RODAPE - l.height) // 2), l)
        x += l.width + 22
    d.text((x + 4, H - RODAPE + 24), 'Laboratório de Plasmas e Processos',
           font=fonte(17, True), fill=AZUL)
    d.text((x + 4, H - RODAPE + 50), 'Instituto Tecnológico de Aeronáutica',
           font=fonte(15), fill=CINZA)
    im.save(destino)


def banner(logo_ita, logo_lpp, destino):
    """Banner do topo do guia de inicio (gui/banner_lpp.png): faixa azul do LPP
    com o prisma e o nome do programa, e rodape branco com as logos. Gerado em
    escala 2x para ficar nitido em telas com escala do Windows acima de 100%."""
    E = 2
    W, H, RODAPE = 760 * E, 168 * E, 52 * E
    im = Image.new('RGB', (W, H), AZUL)
    d = ImageDraw.Draw(im, 'RGBA')
    prisma(d, 92 * E, 58 * E, 64 * E, largura=2 * E, raio_esp=60 * E)
    d.text((196 * E, 22 * E), 'SACFFM', font=fonte(38 * E), fill=BRANCO)
    d.text((198 * E, 72 * E), 'Software de Análise e Caracterização de Filmes Finos Multicamadas',
           font=fonte(13 * E), fill=(220, 230, 242))
    d.rectangle([0, H - RODAPE, W, H], fill=BRANCO)
    d.line([(0, H - RODAPE), (W, H - RODAPE)], fill=(214, 221, 230), width=E)
    x = 18 * E
    for logo in (logo_ita, logo_lpp):
        if logo is None:
            continue
        l = cabe(logo, 120 * E, RODAPE - 16 * E)
        im.paste(l, (x, H - RODAPE + (RODAPE - l.height) // 2), l)
        x += l.width + 16 * E
    d.text((x + 4 * E, H - RODAPE + 9 * E), 'Laboratório de Plasmas e Processos',
           font=fonte(13 * E), fill=AZUL)
    d.text((x + 4 * E, H - RODAPE + 28 * E), 'Instituto Tecnológico de Aeronáutica',
           font=fonte(11 * E), fill=CINZA)
    im.save(destino, optimize=True)


def icone(destino_ico):
    S = 1024
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([24, 24, S - 24, S - 24], radius=200, fill=AZUL)
    prisma(d, S * 0.44, S * 0.52, S * 0.50, largura=40, raio_esp=S * 0.32)
    tamanhos = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    im.save(destino_ico, sizes=tamanhos)
    return im


def wizard(icone_img, saida):
    for escala, sufixo in ((1, ''), (2, '_2x')):
        W, H = 164 * escala, 314 * escala
        g = Image.new('RGB', (W, H), AZUL)
        d = ImageDraw.Draw(g)
        ic = icone_img.resize((110 * escala, 110 * escala), Image.LANCZOS)
        g.paste(ic, ((W - ic.width) // 2, 70 * escala), ic)
        f = fonte(26 * escala, True)
        tw = d.textlength('SACFFM', font=f)
        d.text(((W - tw) / 2, 200 * escala), 'SACFFM', font=f, fill=BRANCO)
        f2 = fonte(11 * escala)
        for i, linha in enumerate(('LPP · ITA',)):
            tw = d.textlength(linha, font=f2)
            d.text(((W - tw) / 2, 240 * escala), linha, font=f2, fill=(200, 214, 230))
        g.save(os.path.join(saida, f'wizard_grande{sufixo}.bmp'))
        p = Image.new('RGB', (55 * escala, 55 * escala), BRANCO)
        ic = icone_img.resize((51 * escala, 51 * escala), Image.LANCZOS)
        p.paste(ic, (2 * escala, 2 * escala), ic)
        p.save(os.path.join(saida, f'wizard_pequena{sufixo}.bmp'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lpp', default=os.path.join(AQUI, 'assets', 'logo_LPP.png'))
    ap.add_argument('--saida', default=os.path.join(AQUI, 'build_assets'))
    a = ap.parse_args()
    os.makedirs(a.saida, exist_ok=True)
    ita = Image.open(os.path.join(AQUI, 'assets', 'logo_ITA.png')).convert('RGBA')
    lpp = Image.open(a.lpp).convert('RGBA') if os.path.exists(a.lpp) else None
    if lpp is None:
        print('aviso: logo do LPP nao encontrada; splash so com a logo do ITA', file=sys.stderr)
    splash(ita, lpp, os.path.join(a.saida, 'splash.png'))
    banner(ita, lpp, os.path.join(a.saida, 'banner_lpp.png'))
    ic = icone(os.path.join(a.saida, 'sacffm.ico'))
    ic.resize((256, 256), Image.LANCZOS).save(os.path.join(a.saida, 'sacffm_256.png'))
    wizard(ic, a.saida)
    print('imagens geradas em', a.saida)


if __name__ == '__main__':
    main()
