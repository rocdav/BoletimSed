import gradio as gr
import camelot
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from fpdf import FPDF
from fpdf.enums import XPos, YPos
import tempfile
import os
import matplotlib
import shutil
import colorsys
from datetime import datetime
matplotlib.use('Agg')

# Configurações globais
ESCALA_MAXIMA_NOTAS = 12  # Aumentado para melhor visualização
LIMITE_APROVACAO_NOTA = 5
LIMITE_APROVACAO_FREQ = 75
BIMESTRES = ['1º Bimestre', '2º Bimestre', '3º Bimestre', '4º Bimestre']
CONCEITOS_VALIDOS = ['ES', 'EP', 'ET']  # Conceitos não numéricos válidos

def converter_nota(valor):
    """Converte valor de nota para float, tratando casos especiais e conceitos."""
    if pd.isna(valor) or valor == '-' or valor == 'N' or valor == '' or valor == 'None':
        return None
    
    # Se for string, limpar e verificar se é conceito
    if isinstance(valor, str):
        valor_limpo = valor.strip().upper()
        if valor_limpo in CONCEITOS_VALIDOS:
            # Converter conceitos para valores numéricos
            conceitos_map = {'ET': 10, 'ES': 8, 'EP': 6}
            return conceitos_map.get(valor_limpo)
        
        # Tentar converter para número
        try:
            return float(valor_limpo.replace(',', '.'))
        except:
            return None
    
    # Se for número, retornar diretamente
    if isinstance(valor, (int, float)):
        return float(valor)
    
    return None

def calcular_media_bimestres(notas):
    """Calcula média considerando apenas bimestres com notas válidas."""
    notas_validas = [nota for nota in notas if nota is not None]
    if not notas_validas:
        return 0
    return sum(notas_validas) / len(notas_validas)

def calcular_frequencia_media(frequencias):
    """Calcula média de frequência considerando apenas bimestres cursados."""
    freq_validas = []
    for freq in frequencias:
        try:
            # Limpar string e converter para número
            if isinstance(freq, str):
                freq = freq.strip().replace('%', '').replace(',', '.')
            if freq and freq != '-':
                valor = float(freq)
                if valor > 0:  # Considerar apenas frequências positivas
                    freq_validas.append(valor)
        except:
            continue
    
    if not freq_validas:
        return 0
    return sum(freq_validas) / len(freq_validas)

def extrair_tabelas_pdf(pdf_path):
    """Extrai tabelas do PDF e retorna um DataFrame processado."""
    try:
        tables = camelot.read_pdf(pdf_path, pages='all', flavor='lattice')
        print(f"Tabelas extraídas: {len(tables)}")
        
        if len(tables) == 0:
            raise ValueError("Nenhuma tabela foi extraída do PDF.")
        
        # Processar todas as tabelas para informações do aluno
        info_aluno = {}
        tabela_notas = None
        
        for table in tables:
            df_temp = table.df
            # Procurar informações do aluno
            for i, row in df_temp.iterrows():
                row_text = ' '.join(str(x) for x in row if str(x).strip())
                
                if 'Nome do Aluno' in row_text:
                    # Pegar próxima linha não vazia
                    next_rows = df_temp.iloc[i+1:]
                    for _, next_row in next_rows.iterrows():
                        nome = ' '.join(str(x).strip() for x in next_row if str(x).strip() and str(x).strip() != 'nan')
                        if nome:
                            info_aluno['nome'] = nome
                            break
                            
                elif 'RA' in row_text and not row_text.startswith('AC'):
                    next_rows = df_temp.iloc[i+1:]
                    for _, next_row in next_rows.iterrows():
                        ra = ' '.join(str(x).strip() for x in next_row if str(x).strip() and str(x).strip() != 'nan')
                        if ra:
                            info_aluno['ra'] = ra
                            break
                            
                elif 'Escola' in row_text:
                    next_rows = df_temp.iloc[i+1:]
                    for _, next_row in next_rows.iterrows():
                        escola = ' '.join(str(x).strip() for x in next_row if str(x).strip() and str(x).strip() != 'nan')
                        if escola:
                            info_aluno['escola'] = escola
                            break
                            
                elif 'Turma' in row_text:
                    next_rows = df_temp.iloc[i+1:]
                    for _, next_row in next_rows.iterrows():
                        turma = ' '.join(str(x).strip() for x in next_row if str(x).strip() and str(x).strip() != 'nan')
                        if turma:
                            info_aluno['turma'] = turma
                            break
            
            # Verificar se é a tabela de notas
            if any('Disciplina' in str(col) for col in df_temp.iloc[0]) or \
               any('Bimestre' in str(col) for col in df_temp.iloc[0]):
                tabela_notas = df_temp
        
        if tabela_notas is None:
            raise ValueError("Não foi possível encontrar a tabela de notas.")
            
        # Processar tabela de notas
        df = tabela_notas.copy()
        
        # Renomear colunas
        df = df.rename(columns={
            0: 'Disciplina',
            1: 'Nota B1', 2: 'Freq B1', 3: '%Freq B1', 4: 'AC B1',
            5: 'Nota B2', 6: 'Freq B2', 7: '%Freq B2', 8: 'AC B2',
            9: 'Nota B3', 10: 'Freq B3', 11: '%Freq B3', 12: 'AC B3',
            13: 'Nota B4', 14: 'Freq B4', 15: '%Freq B4', 16: 'AC B4',
            17: 'CF', 18: 'Nota Final', 19: 'Freq Final', 20: 'AC Final'
        })
        
        # Limpar dados
        for col in df.columns:
            df[col] = df[col].apply(lambda x: str(x).strip())
        
        # Filtrar linhas vazias ou cabeçalhos repetidos
        df = df[df['Disciplina'].apply(lambda x: x != '' and 'Disciplina' not in x)]
        
        if df.empty:
            raise ValueError("A tabela de notas está vazia após o processamento.")
        
        # Adicionar informações do aluno ao DataFrame
        print("Informações do aluno encontradas:", info_aluno)
        for key, value in info_aluno.items():
            df.attrs[key] = value
        
        return df
        
    except Exception as e:
        print(f"Erro na extração das tabelas: {str(e)}")
        raise

def obter_disciplinas_validas(df):
    """Identifica disciplinas válidas no boletim com seus dados."""
    colunas_notas = ['Nota B1', 'Nota B2', 'Nota B3', 'Nota B4']
    colunas_freq = ['%Freq B1', '%Freq B2', '%Freq B3', '%Freq B4']
    
    disciplinas_dados = []
    
    for _, row in df.iterrows():
        disciplina = row['Disciplina']
        if pd.isna(disciplina) or disciplina == '':
            continue
        
        # Coletar notas e frequências
        notas = []
        freqs = []
        bimestres_cursados = []
        
        for i, (col_nota, col_freq) in enumerate(zip(colunas_notas, colunas_freq), 1):
            nota = converter_nota(row[col_nota])
            freq = row[col_freq] if col_freq in row else None
            
            if nota is not None or (freq and freq != '-'):
                bimestres_cursados.append(i)
                notas.append(nota if nota is not None else 0)
                freqs.append(freq)
            else:
                notas.append(None)
                freqs.append(None)
        
        # Calcular médias apenas se houver dados válidos
        if bimestres_cursados:
            media_notas = calcular_media_bimestres(notas)
            media_freq = calcular_frequencia_media(freqs)
            
            disciplinas_dados.append({
                'disciplina': disciplina,
                'notas': notas,
                'frequencias': freqs,
                'media_notas': media_notas,
                'media_freq': media_freq,
                'bimestres_cursados': bimestres_cursados
            })
    
    return disciplinas_dados
    
def gerar_paleta_cores(n_cores):
    """Gera uma paleta de cores distintas para o número de disciplinas."""
    cores_base = [
        '#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd',
        '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf',
        '#393b79', '#637939', '#8c6d31', '#843c39', '#7b4173'
    ]
    
    if n_cores > len(cores_base):
        HSV_tuples = [(x/n_cores, 0.7, 0.85) for x in range(n_cores)]
        cores_extras = ['#%02x%02x%02x' % tuple(int(x*255) for x in colorsys.hsv_to_rgb(*hsv)) 
                       for hsv in HSV_tuples]
        return cores_extras
    
    return cores_base[:n_cores]

def plotar_evolucao_bimestres(disciplinas_dados, temp_dir):
    """Plota gráfico de evolução das notas por bimestre."""
    n_disciplinas = len(disciplinas_dados)
    
    if n_disciplinas == 0:
        raise ValueError("Nenhuma disciplina válida encontrada para plotar.")
    
    # Calcular tamanho da figura para A4 (proporção 1:√2)
    plt.figure(figsize=(11.69, 8.27))  # Tamanho A4 em polegadas
    
    cores = gerar_paleta_cores(n_disciplinas)
    marcadores = ['o', 's', '^', 'D', 'v', '<', '>', 'p', 'h', '*']
    estilos_linha = ['-', '--', '-.', ':', '-', '--', '-.', ':', '-', '--']
    
    plt.grid(True, linestyle='--', alpha=0.3, zorder=0)
    
    for idx, disc_data in enumerate(disciplinas_dados):
        notas = pd.Series(disc_data['notas'])
        bimestres_cursados = disc_data['bimestres_cursados']
        
        if bimestres_cursados:
            notas_validas = [nota for i, nota in enumerate(notas, 1) if i in bimestres_cursados and nota is not None]
            bimestres = [bim for bim in bimestres_cursados if notas[bim-1] is not None]
            
            if notas_validas:
                plt.plot(bimestres, notas_validas,
                        color=cores[idx % len(cores)],
                        marker=marcadores[idx % len(marcadores)],
                        markersize=8,
                        linewidth=2,
                        label=disc_data['disciplina'],
                        linestyle=estilos_linha[idx % len(estilos_linha)],
                        alpha=0.8)
                
                for x, y in zip(bimestres, notas_validas):
                    if y is not None:
                        plt.annotate(f"{y:.1f}", (x, y),
                                   textcoords="offset points",
                                   xytext=(0, 5),
                                   ha='center',
                                   fontsize=8)
    
    plt.title('Evolução das Médias por Disciplina ao Longo dos Bimestres',
             pad=20, fontsize=12, fontweight='bold')
    plt.xlabel('Bimestres', fontsize=10)
    plt.ylabel('Notas', fontsize=10)
    plt.xticks([1, 2, 3, 4], ['1º Bim', '2º Bim', '3º Bim', '4º Bim'])
    plt.ylim(0, ESCALA_MAXIMA_NOTAS)
    
    # Adicionar linha de aprovação
    plt.axhline(y=LIMITE_APROVACAO_NOTA, color='r', linestyle='--', alpha=0.3)
    plt.text(0.02, LIMITE_APROVACAO_NOTA + 0.1, 'Média mínima para aprovação',
             transform=plt.gca().get_yaxis_transform(), color='r', alpha=0.5)
    
    # Ajustar legenda baseado no número de disciplinas
    if n_disciplinas > 8:
        plt.legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize=8,
                  ncol=max(1, n_disciplinas // 12))
    else:
        plt.legend(bbox_to_anchor=(1.05, 1), loc='upper left', ncol=1)
    
    plt.tight_layout()
    
    plot_path = os.path.join(temp_dir, 'evolucao_notas.png')
    plt.savefig(plot_path, bbox_inches='tight', dpi=300)
    plt.close()
    return plot_path

def plotar_graficos_destacados(disciplinas_dados, temp_dir):
    """Plota gráficos de médias e frequências com destaques."""
    n_disciplinas = len(disciplinas_dados)
    
    if not n_disciplinas:
        raise ValueError("Nenhuma disciplina válida encontrada no boletim.")
    
    # Criar figura e subplots com mais espaço
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 12), height_ratios=[1, 1])
    plt.subplots_adjust(hspace=0.6)  # Aumentar espaço entre os gráficos
    
    disciplinas = [d['disciplina'] for d in disciplinas_dados]
    medias_notas = [d['media_notas'] for d in disciplinas_dados]
    medias_freq = [d['media_freq'] for d in disciplinas_dados]
    
    # Adicionar margem para evitar sobreposição
    ax1.margins(x=0.1)
    ax2.margins(x=0.1)
    
    cores_notas = ['red' if media < LIMITE_APROVACAO_NOTA else '#2ecc71' for media in medias_notas]
    cores_freq = ['red' if media < LIMITE_APROVACAO_FREQ else '#2ecc71' for media in medias_freq]
    
    media_global = np.mean(medias_notas)
    freq_global = np.mean(medias_freq)
    
    # Gráfico de notas
    barras_notas = ax1.bar(disciplinas, medias_notas, color=cores_notas)
    ax1.set_title('Média de Notas por Disciplina', pad=20, fontsize=12, fontweight='bold')
    ax1.set_ylim(0, ESCALA_MAXIMA_NOTAS)
    ax1.grid(True, axis='y', alpha=0.3, linestyle='--')
    
    # Melhorar a apresentação dos rótulos
    ax1.tick_params(axis='x', rotation=45, labelsize=8)
    ax1.set_xticklabels(disciplinas, ha='right', va='center')
    ax1.set_ylabel('Notas', fontsize=10, labelpad=10)
    
    # Adicionar linha de média mínima com área sombreada
    ax1.axhline(y=LIMITE_APROVACAO_NOTA, color='r', linestyle='--', alpha=0.3)
    ax1.fill_between([ax1.get_xlim()[0], ax1.get_xlim()[1]], 
                    0, LIMITE_APROVACAO_NOTA, 
                    color='red', alpha=0.1)
    ax1.text(0.02, LIMITE_APROVACAO_NOTA + 0.1, 'Média mínima (5,0)',
             transform=ax1.get_yaxis_transform(), color='r', alpha=0.7,
             bbox=dict(facecolor='white', edgecolor='none', alpha=0.8))
    
    # Valores nas barras
    for barra in barras_notas:
        altura = barra.get_height()
        ax1.text(barra.get_x() + barra.get_width()/2., altura + 0.1,
                f'{altura:.1f}',
                ha='center', va='bottom', fontsize=8,
                bbox=dict(facecolor='white', edgecolor='none', alpha=0.8))
    
    # Gráfico de frequências
    barras_freq = ax2.bar(disciplinas, medias_freq, color=cores_freq)
    ax2.set_title('Frequência Média por Disciplina', pad=20, fontsize=12, fontweight='bold')
    ax2.set_ylim(0, 110)  # Aumentar limite para acomodar rótulos
    ax2.grid(True, axis='y', alpha=0.3, linestyle='--')
    
    # Melhorar a apresentação dos rótulos
    ax2.tick_params(axis='x', rotation=45, labelsize=8)
    ax2.set_xticklabels(disciplinas, ha='right', va='center')
    ax2.set_ylabel('Frequência (%)', fontsize=10, labelpad=10)
    
    # Adicionar linha de frequência mínima com área sombreada
    ax2.axhline(y=LIMITE_APROVACAO_FREQ, color='r', linestyle='--', alpha=0.3)
    ax2.fill_between([ax2.get_xlim()[0], ax2.get_xlim()[1]], 
                    0, LIMITE_APROVACAO_FREQ, 
                    color='red', alpha=0.1)
    ax2.text(0.02, LIMITE_APROVACAO_FREQ + 1, 'Frequência mínima (75%)',
             transform=ax2.get_yaxis_transform(), color='r', alpha=0.7,
             bbox=dict(facecolor='white', edgecolor='none', alpha=0.8))
    
    # Valores nas barras
    for barra in barras_freq:
        altura = barra.get_height()
        ax2.text(barra.get_x() + barra.get_width()/2., altura + 1,
                f'{altura:.1f}%',
                ha='center', va='bottom', fontsize=8,
                bbox=dict(facecolor='white', edgecolor='none', alpha=0.8))
    
    # Título global com informações de média
    plt.suptitle(
        f'Desempenho Geral\nMédia Global: {media_global:.1f} | Frequência Global: {freq_global:.1f}%',
        y=0.98, fontsize=14, fontweight='bold'
    )
    
    if freq_global < LIMITE_APROVACAO_FREQ:
        plt.figtext(0.5, 0.01,
                   "ATENÇÃO: Risco de Reprovação por Baixa Frequência",
                   ha="center", fontsize=11, color="red", weight='bold',
                   bbox=dict(facecolor='white', edgecolor='red', pad=5))
    
    plt.tight_layout()
    
    plot_path = os.path.join(temp_dir, 'medias_frequencias.png')
    plt.savefig(plot_path, bbox_inches='tight', dpi=300)
    plt.close()
    return plot_path

def gerar_relatorio_pdf(df, disciplinas_dados, grafico1_path, grafico2_path):
    """Gera relatório PDF com os gráficos e análises."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=20)  # Aumentar margem
    pdf.add_page()
    
    # Cabeçalho
    pdf.set_font('Helvetica', 'B', 18)
    pdf.cell(0, 10, 'Relatório de Desempenho Escolar', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='C')
    pdf.ln(15)  # Aumentar espaço após título
    
    # Informações do aluno
    pdf.set_font('Helvetica', 'B', 12)
    pdf.set_fill_color(240, 240, 240)  # Cinza claro para o fundo
    pdf.cell(0, 10, 'Informações do Aluno', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L', fill=True)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(5)
    
    pdf.set_font('Helvetica', '', 11)
    if hasattr(df, 'attrs'):
        for campo, valor in [
            ('nome', 'Nome'),
            ('ra', 'RA'),
            ('escola', 'Escola'),
            ('turma', 'Turma')
        ]:
            if campo in df.attrs and df.attrs[campo].strip():
                # Rótulo em negrito
                pdf.set_font('Helvetica', 'B', 11)
                pdf.cell(20, 7, f'{valor}:', 0, new_x=XPos.RIGHT, new_y=YPos.TOP)
                # Valor normal
                pdf.set_font('Helvetica', '', 11)
                pdf.cell(0, 7, df.attrs[campo], 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    
    pdf.ln(10)
    
    # Data do relatório
    data_atual = datetime.now().strftime('%d/%m/%Y')
    pdf.set_font('Helvetica', 'I', 10)
    pdf.cell(0, 5, f'Data de geração: {data_atual}', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='R')
    pdf.ln(15)
    
    # Seção de gráficos
    pdf.set_font('Helvetica', 'B', 14)
    pdf.set_fill_color(240, 240, 240)
    pdf.cell(0, 10, 'Análise Gráfica', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L', fill=True)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(10)
    
    pdf.image(grafico1_path, x=10, w=190)
    pdf.ln(15)
    pdf.image(grafico2_path, x=10, w=190)
    pdf.ln(15)
    
    # Seção de Análise
    pdf.set_font('Helvetica', 'B', 14)
    pdf.set_fill_color(240, 240, 240)
    pdf.cell(0, 10, 'Análise Detalhada', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L', fill=True)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(10)
    
    # Calcular médias globais
    medias_notas = [d['media_notas'] for d in disciplinas_dados]
    medias_freq = [d['media_freq'] for d in disciplinas_dados]
    media_global = np.mean(medias_notas)
    freq_global = np.mean(medias_freq)
    
    # Resumo geral com box
    pdf.set_font('Helvetica', 'B', 12)
    pdf.set_fill_color(245, 245, 245)
    pdf.cell(0, 8, 'Resumo Geral:', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L', fill=True)
    pdf.ln(5)
    
    pdf.set_font('Helvetica', '', 11)
    pdf.cell(0, 7, f'Média Global: {media_global:.1f}', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L')
    pdf.cell(0, 7, f'Frequência Global: {freq_global:.1f}%', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L')
    pdf.ln(10)
    
    # Pontos de Atenção
    pdf.set_font('Helvetica', 'B', 12)
    pdf.set_fill_color(245, 245, 245)
    pdf.cell(0, 8, 'Pontos de Atenção:', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L', fill=True)
    pdf.ln(5)
    
    # Disciplinas com baixo desempenho
    disciplinas_risco = []
    for disc_data in disciplinas_dados:
        avisos = []
        if disc_data['media_notas'] < LIMITE_APROVACAO_NOTA:
            avisos.append(f"Média de notas abaixo de {LIMITE_APROVACAO_NOTA} ({disc_data['media_notas']:.1f})")
        if disc_data['media_freq'] < LIMITE_APROVACAO_FREQ:
            avisos.append(f"Frequência abaixo de {LIMITE_APROVACAO_FREQ}% ({disc_data['media_freq']:.1f}%)")
        
        if avisos:
            disciplinas_risco.append((disc_data['disciplina'], avisos))
    
    if disciplinas_risco:
        for disc, avisos in disciplinas_risco:
            pdf.set_font('Helvetica', 'B', 10)
            pdf.cell(0, 7, f'- {disc}:', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L')
            pdf.set_font('Helvetica', '', 10)
            for aviso in avisos:
                pdf.cell(15)  # Aumentar indentação
                pdf.cell(0, 6, f'- {aviso}', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L')
            pdf.ln(2)  # Espaço entre disciplinas
    else:
        pdf.cell(0, 7, 'Nenhum problema identificado.', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L')
    
    # Rodapé
    pdf.set_y(-35)  # Aumentar espaço do rodapé
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(5)
    pdf.set_font('Helvetica', 'I', 8)
    pdf.multi_cell(0, 5, 
                  'Este relatório é uma análise automática e deve ser validado junto à secretaria da escola.\n' +
                  'Dados gerados com base nas informações disponíveis até o momento da geração deste documento.',
                  align='C')
    
    # Salvar PDF
    temp_pdf = tempfile.NamedTemporaryFile(delete=False, suffix='.pdf')
    pdf_path = temp_pdf.name
    pdf.output(pdf_path)
    return pdf_path

def processar_boletim(file):
    """Função principal que processa o boletim e gera o relatório."""
    temp_dir = None
    try:
        if file is None:
            return None, "Nenhum arquivo foi fornecido."
        
        temp_dir = tempfile.mkdtemp()
        print(f"Diretório temporário criado: {temp_dir}")
        
        if not hasattr(file, 'name') or not os.path.exists(file.name):
            return None, "Arquivo inválido ou corrompido."
            
        if os.path.getsize(file.name) == 0:
            return None, "O arquivo está vazio."
        
        temp_pdf = os.path.join(temp_dir, 'boletim.pdf')
        shutil.copy2(file.name, temp_pdf)
        print(f"PDF copiado para: {temp_pdf}")
        
        if not os.path.exists(temp_pdf) or os.path.getsize(temp_pdf) == 0:
            return None, "Erro ao copiar o arquivo."
        
        print("Iniciando extração das tabelas...")
        df = extrair_tabelas_pdf(temp_pdf)
        print("Tabelas extraídas com sucesso")
        
        if df is None or df.empty:
            return None, "Não foi possível extrair dados do PDF."
        
        try:
            # Processar disciplinas
            disciplinas_dados = obter_disciplinas_validas(df)
            if not disciplinas_dados:
                return None, "Nenhuma disciplina válida encontrada no boletim."
            
            # Gerar gráficos
            print("Gerando gráficos...")
            grafico1_path = plotar_evolucao_bimestres(disciplinas_dados, temp_dir)
            grafico2_path = plotar_graficos_destacados(disciplinas_dados, temp_dir)
            print("Gráficos gerados")
            
            # Gerar PDF
            print("Gerando relatório PDF...")
            pdf_path = gerar_relatorio_pdf(df, disciplinas_dados, grafico1_path, grafico2_path)
            print("Relatório PDF gerado")
            
            # Criar arquivo de retorno
            output_file = tempfile.NamedTemporaryFile(delete=False, suffix='.pdf')
            output_path = output_file.name
            shutil.copy2(pdf_path, output_path)
                
            return output_path, "Relatório gerado com sucesso!"
            
        except Exception as e:
            return None, f"Erro ao processar os dados: {str(e)}"
        
    except Exception as e:
        print(f"Erro durante o processamento: {str(e)}")
        return None, f"Erro ao processar o boletim: {str(e)}"
        
    finally:
        if temp_dir and os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
                print("Arquivos temporários limpos")
            except Exception as e:
                print(f"Erro ao limpar arquivos temporários: {str(e)}")

# Interface Gradio
iface = gr.Interface(
    fn=processar_boletim,
    inputs=gr.File(label="Upload do Boletim (PDF)"),
    outputs=[
        gr.File(label="Relatório (PDF)"),
        gr.Textbox(label="Status")
    ],
    title="Análise de Boletim Escolar",
    description="Faça upload do boletim em PDF para gerar um relatório com análises e visualizações.",
    allow_flagging="never"
)

if __name__ == "__main__":
    iface.launch(server_name="0.0.0.0")