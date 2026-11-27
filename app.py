import sqlite3
import uuid
import unicodedata
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash

app = Flask(__name__)
app.secret_key = 'chave_super_secreta_serra_saude'
DB_NAME = 'enfermagem.db'

ESPECIALIDADES = [
    "Clínico Geral",
    "Técnico de Enfermagem",
    "Enfermeiro",
    "Pediatria",
    "Ginecologia e Obstetrícia",
    "Cardiologia",
    "Ortopedia e Traumatologia",
    "Neurologia",
    "Oftalmologia",
    "Dermatologia",
    "Endocrinologia e Metabologia",
    "Gastroenterologia",
    "Urologia",
    "Psiquiatria"
]

def normalizar_texto(texto):
    """Remove acentos, espaços extras e converte para minúsculo para comparação justa."""
    if not texto:
        return ""
    texto = str(texto).strip().lower()
    texto = unicodedata.normalize('NFD', texto)
    texto = ''.join(c for c in texto if unicodedata.category(c) != 'Mn')
    return " ".join(texto.split())

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    
    # Tabela de Usuários (Admin e Profissionais)
    c.execute('''
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            cpf_coren TEXT UNIQUE NOT NULL,
            matricula TEXT DEFAULT '',
            unidade TEXT DEFAULT 'UPA de Serra Sede',
            senha TEXT NOT NULL,
            especialidade TEXT NOT NULL,
            is_admin INTEGER DEFAULT 0,
            tentativas_usadas INTEGER DEFAULT 0,
            limite_tentativas INTEGER DEFAULT 3,
            aprovado INTEGER DEFAULT 0,
            melhor_nota REAL DEFAULT 0.0,
            acertos_ultima INTEGER DEFAULT 0,
            erros_ultima INTEGER DEFAULT 0,
            codigo_certificado TEXT,
            data_aprovacao TEXT
        )
    ''')

    # Tabela de Estudos de Caso (Protocolo de Classificação de Risco)
    c.execute('''
        CREATE TABLE IF NOT EXISTS questoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            especialidade TEXT NOT NULL,
            titulo TEXT NOT NULL,
            relato_caso TEXT NOT NULL,
            antecedentes TEXT NOT NULL,
            sinais_vitais TEXT NOT NULL,
            gab_queixa TEXT NOT NULL,
            gab_disc_geral TEXT NOT NULL,
            gab_disc_especifico TEXT NOT NULL,
            gab_classificacao TEXT NOT NULL
        )
    ''')

    # Criar Admin padrão se não existir
    admin = c.execute("SELECT * FROM usuarios WHERE cpf_coren = 'admin'").fetchone()
    if not admin:
        c.execute('''
            INSERT INTO usuarios (nome, cpf_coren, senha, especialidade, is_admin)
            VALUES (?, ?, ?, ?, ?)
        ''', ('Coordenação Geral de Saúde', 'admin', 'admin123', 'Administrador Sistema', 1))

    # Inserir os 5 Estudos de Caso das folhas na especialidade Enfermeiro
    qtd_questoes = c.execute("SELECT COUNT(*) as total FROM questoes").fetchone()['total']
    if qtd_questoes == 0:
        casos_folhas = [
            (
                "Enfermeiro",
                "ESTUDO DE CASO 01",
                "J.C.S., sexo masculino, 58 anos, pardo, motorista de aplicativo. Dá entrada na classificação de risco deambulando com dificuldade, fácies de dor, mão fechada sobre o esterno. Relata dor intensa com início há 30 minutos, no \"meio do peito\", em queimação, enquanto dirigia, sem fator de melhora ao repouso. Refere irradiação para o membro superior esquerdo e região mandibular, apresentando sudorese fria, náuseas e falta de ar.",
                "HAS, DM2, dislipidemia e tabagismo ativo (30 maços/ano). Uso irregular das medicações. Nega alergia. Pai faleceu de infarto agudo do miocárdio (IAM) aos 55 anos.",
                "PA: 158/96 mmHg; FC: 108 bpm; SpO₂: 94%.",
                "Dor torácica",
                "Dor torácica",
                "Dor precordial",
                "Laranja"
            ),
            (
                "Enfermeiro",
                "ESTUDO DE CASO 02",
                "M.A.S., sexo feminino, 66 anos, parda, aposentada. Paciente chega à classificação de risco acompanhada pelo filho, relatando desconforto epigástrico e dor em região dorsal, iniciado hoje, há 20 minutos, após caminhada. Tomou um antiácido (hidróxido de alumínio) em casa há 25 minutos, sem melhora. Nega vômitos, mas refere eructações frequentes, tontura leve, palidez e fadiga súbita.",
                "DM, HAS, hipotireoidismo. Uso regular das medicações. Nega alergia. Nega histórico prévio de gastrite ou úlcera péptica.",
                "PA: 102/64 mmHg; FC: 54 bpm; SpO₂: 95%. Escala Visual Analógica: Intensidade 01 (leve).",
                "Dor epigástrica",
                "Dor abdominal",
                "Dor epigástrica em idosa diabética",
                "Laranja"
            ),
            (
                "Enfermeiro",
                "ESTUDO DE CASO 03",
                "M.S.A., 32 anos, sexo feminino, chega na classificação de risco deambulando, acompanhada de familiar, relatando crise de ansiedade iniciada há cerca de quatro horas após um conflito no ambiente de trabalho. Paciente lúcida, orientada, colaborativa, fácies de apreensão, inquietação motora e sofrimento psíquico evidente. Refere dificuldade acentuada de concentração, irritabilidade, impaciência e uma sensação constante de estar \"no limite\". Nega ideação suicida, autoagressão ou sintomas psicóticos.",
                "Ansiedade, porém não faz uso regular de medicação.",
                "FC: 90 bpm; HGT: 80 mg/dL.",
                "Crise de ansiedade",
                "Saúde mental",
                "Ansiedade sem risco de autoagressão",
                "Verde"
            ),
            (
                "Enfermeiro",
                "ESTUDO DE CASO 04",
                "J.M.S., sexo masculino, 67 anos. Chega à classificação de risco acompanhado pela esposa, com auxílio de cadeira de rodas. Esposa relata que há cerca de 48 horas atrás o paciente acordou com \"fraqueza e peso no braço e na perna esquerda\". Como não sentia dor, achou que era \"mau jeito ao dormir\", mas hoje notou que a dificuldade para segurar objetos e andar piorou. Paciente alerta, lúcido, respondendo às perguntas com fala arrastada, mas compreensível. Ao estender os braços por 10 segundos, o membro superior esquerdo cai lentamente.",
                "HAS e DM, com uso irregular das medicações. Nega alergia. Nega episódios prévios de AVC ou cirurgias recentes.",
                "HGT: 142 mg/dL.",
                "Déficit neurológico focal",
                "Alteração neurológica",
                "Déficit neurológico agudo",
                "Laranja"
            ),
            (
                "Enfermeiro",
                "ESTUDO DE CASO 05",
                "M.S.O., 28 anos, chega deambulando na classificação de risco, sem acompanhante, referindo cefaleia frontal intensa, vertigem, edema em MMII e que está vendo \"pontinhos brilhantes\", queixas iniciadas há 2 horas. Relata estar com 34 semanas de gestação.",
                "Nega comorbidades e consultas de pré-natal até o momento, sem intercorrências.",
                "PA: 180/120 mmHg; FC: 108 bpm; SpO₂: 95%; HGT: 70 mg/dL; Temperatura Axilar: 36,4 °C.",
                "Cefaleia intensa em gestante",
                "Gestante",
                "Sinais de iminência de eclâmpsia",
                "Laranja"
            )
        ]
        c.executemany('''
            INSERT INTO questoes (
                especialidade, titulo, relato_caso, antecedentes, sinais_vitais,
                gab_queixa, gab_disc_geral, gab_disc_especifico, gab_classificacao
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', casos_folhas)

    conn.commit()
    conn.close()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session or not session.get('is_admin'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- ROTAS ---

@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        especialidade = request.form.get('especialidade', '').strip()
        login_input = request.form['login'].strip()
        senha = request.form['senha'].strip()
        
        if not especialidade:
            flash('Selecione sua especialidade.', 'error')
            return render_template('login.html', especialidades=ESPECIALIDADES)

        conn = get_db()
        user = conn.execute("SELECT * FROM usuarios WHERE cpf_coren = ? AND senha = ?", (login_input, senha)).fetchone()
        conn.close()
        
        if user:
            if user['is_admin']:
                if especialidade != 'Administrador Sistema':
                    flash('Selecione corretamente a sua especialidade.', 'error')
                    return render_template('login.html', especialidades=ESPECIALIDADES)
                
                session['user_id'] = user['id']
                session['nome'] = user['nome']
                session['is_admin'] = True
                session['especialidade_ativa'] = 'Enfermeiro'
                return redirect(url_for('admin_dashboard'))

            if especialidade == 'Administrador Sistema' or user['especialidade'] != especialidade:
                flash('Selecione corretamente a sua especialidade.', 'error')
                return render_template('login.html', especialidades=ESPECIALIDADES)

            session['user_id'] = user['id']
            session['nome'] = user['nome']
            session['is_admin'] = False
            session['especialidade_ativa'] = especialidade
            return redirect(url_for('aluno_dashboard'))
        else:
            flash('Credenciais inválidas. Verifique seu identificador e senha.', 'error')
            
    return render_template('login.html', especialidades=ESPECIALIDADES)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# --- PAINEL ADMIN ---
@app.route('/admin')
@admin_required
def admin_dashboard():
    esp_ativa = session.get('especialidade_ativa', 'Enfermeiro')
    conn = get_db()
    tecnicos = conn.execute("SELECT * FROM usuarios WHERE is_admin = 0 AND especialidade = ? ORDER BY id DESC", (esp_ativa,)).fetchall()
    questoes = conn.execute("SELECT * FROM questoes WHERE especialidade = ? ORDER BY id ASC", (esp_ativa,)).fetchall()
    conn.close()
    return render_template('admin.html', tecnicos=tecnicos, questoes=questoes, especialidade=esp_ativa, especialidades=ESPECIALIDADES)

@app.route('/admin/trocar_especialidade', methods=['POST'])
@admin_required
def trocar_especialidade():
    nova_esp = request.form.get('especialidade')
    if nova_esp in ESPECIALIDADES:
        session['especialidade_ativa'] = nova_esp
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/cadastrar_tecnico', methods=['POST'])
@admin_required
def cadastrar_tecnico():
    nome = request.form['nome'].strip()
    cpf_coren = request.form['cpf_coren'].strip()
    matricula = request.form.get('matricula', '').strip()
    unidade = request.form.get('unidade', 'UPA de Serra Sede').strip()
    senha = request.form['senha'].strip()
    especialidade = request.form.get('especialidade_cadastro', '').strip()
    
    if especialidade not in ESPECIALIDADES:
        flash('Selecione uma especialidade válida para o cadastro.', 'error')
        return redirect(url_for('admin_dashboard'))

    conn = get_db()
    try:
        conn.execute('''
            INSERT INTO usuarios (nome, cpf_coren, matricula, unidade, senha, especialidade, is_admin) 
            VALUES (?, ?, ?, ?, ?, ?, 0)
        ''', (nome, cpf_coren, matricula, unidade, senha, especialidade))
        conn.commit()
        session['especialidade_ativa'] = especialidade
        flash(f'Profissional cadastrado em {especialidade} com sucesso!', 'success')
    except sqlite3.IntegrityError:
        flash('Erro: CPF, CRM ou COREN já cadastrado no sistema.', 'error')
    finally:
        conn.close()
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/liberar_tentativas/<int:user_id>', methods=['POST'])
@admin_required
def liberar_tentativas(user_id):
    extras = int(request.form['extras'])
    if 1 <= extras <= 7:
        conn = get_db()
        conn.execute("UPDATE usuarios SET limite_tentativas = limite_tentativas + ? WHERE id = ?", (extras, user_id))
        conn.commit()
        conn.close()
        flash(f'{extras} tentativa(s) extra(s) liberada(s) com sucesso!', 'success')
    else:
        flash('Quantidade inválida. Escolha entre 1 e 7 tentativas.', 'error')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/adicionar_questao', methods=['POST'])
@admin_required
def adicionar_questao():
    especialidade = session.get('especialidade_ativa', 'Enfermeiro')
    titulo = request.form['titulo'].strip()
    relato_caso = request.form['relato_caso'].strip()
    antecedentes = request.form['antecedentes'].strip()
    sinais_vitais = request.form['sinais_vitais'].strip()
    gab_queixa = request.form['gab_queixa'].strip()
    gab_disc_geral = request.form['gab_disc_geral'].strip()
    gab_disc_especifico = request.form['gab_disc_especifico'].strip()
    gab_classificacao = request.form['gab_classificacao'].strip()
    
    conn = get_db()
    conn.execute('''
        INSERT INTO questoes (
            especialidade, titulo, relato_caso, antecedentes, sinais_vitais,
            gab_queixa, gab_disc_geral, gab_disc_especifico, gab_classificacao
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (especialidade, titulo, relato_caso, antecedentes, sinais_vitais, gab_queixa, gab_disc_geral, gab_disc_especifico, gab_classificacao))
    conn.commit()
    conn.close()
    flash(f'Estudo de Caso adicionado à especialidade {especialidade}!', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/editar_gabarito/<int:q_id>', methods=['POST'])
@admin_required
def editar_gabarito(q_id):
    gab_queixa = request.form['gab_queixa'].strip()
    gab_disc_geral = request.form['gab_disc_geral'].strip()
    gab_disc_especifico = request.form['gab_disc_especifico'].strip()
    gab_classificacao = request.form['gab_classificacao'].strip()
    
    conn = get_db()
    conn.execute('''
        UPDATE questoes 
        SET gab_queixa = ?, gab_disc_geral = ?, gab_disc_especifico = ?, gab_classificacao = ?
        WHERE id = ?
    ''', (gab_queixa, gab_disc_geral, gab_disc_especifico, gab_classificacao, q_id))
    conn.commit()
    conn.close()
    flash('Gabarito oficial atualizado com sucesso!', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/remover_questao/<int:q_id>', methods=['POST'])
@admin_required
def remover_questao(q_id):
    conn = get_db()
    conn.execute("DELETE FROM questoes WHERE id = ?", (q_id,))
    conn.commit()
    conn.close()
    flash('Estudo de caso removido com sucesso.', 'success')
    return redirect(url_for('admin_dashboard'))

# --- PAINEL DO PROFISSIONAL ---
@app.route('/painel')
@login_required
def aluno_dashboard():
    if session.get('is_admin'):
        return redirect(url_for('admin_dashboard'))
        
    conn = get_db()
    user = conn.execute("SELECT * FROM usuarios WHERE id = ?", (session['user_id'],)).fetchone()
    total_questoes = conn.execute("SELECT COUNT(*) as total FROM questoes WHERE especialidade = ?", (user['especialidade'],)).fetchone()['total']
    conn.close()
    
    tentativas_restantes = user['limite_tentativas'] - user['tentativas_usadas']
    bloqueado = (tentativas_restantes <= 0) and (user['aprovado'] == 0)
    
    return render_template('aluno.html', user=user, tentativas_restantes=tentativas_restantes, bloqueado=bloqueado, total_questoes=total_questoes)

@app.route('/prova', methods=['GET', 'POST'])
@login_required
def realizar_prova():
    conn = get_db()
    user = conn.execute("SELECT * FROM usuarios WHERE id = ?", (session['user_id'],)).fetchone()
    
    tentativas_restantes = user['limite_tentativas'] - user['tentativas_usadas']
    if tentativas_restantes <= 0 and user['aprovado'] == 0:
        conn.close()
        flash('Suas tentativas esgotaram. Solicite liberação ao Administrador.', 'error')
        return redirect(url_for('aluno_dashboard'))

    questoes = conn.execute("SELECT * FROM questoes WHERE especialidade = ? ORDER BY id ASC LIMIT 30", (user['especialidade'],)).fetchall()

    if len(questoes) == 0:
        conn.close()
        flash(f"Ainda não há estudos de caso cadastrados para {user['especialidade']}. Contate a coordenação.", 'error')
        return redirect(url_for('aluno_dashboard'))

    if request.method == 'POST':
        total_itens = len(questoes) * 4
        acertos_itens = 0
        
        for q in questoes:
            resp_queixa = normalizar_texto(request.form.get(f"queixa_{q['id']}"))
            resp_geral = normalizar_texto(request.form.get(f"geral_{q['id']}"))
            resp_esp = normalizar_texto(request.form.get(f"esp_{q['id']}"))
            resp_class = normalizar_texto(request.form.get(f"class_{q['id']}"))

            if resp_queixa and (resp_queixa == normalizar_texto(q['gab_queixa']) or resp_queixa in normalizar_texto(q['gab_queixa']) or normalizar_texto(q['gab_queixa']) in resp_queixa):
                acertos_itens += 1
            if resp_geral and (resp_geral == normalizar_texto(q['gab_disc_geral']) or resp_geral in normalizar_texto(q['gab_disc_geral']) or normalizar_texto(q['gab_disc_geral']) in resp_geral):
                acertos_itens += 1
            if resp_esp and (resp_esp == normalizar_texto(q['gab_disc_especifico']) or resp_esp in normalizar_texto(q['gab_disc_especifico']) or normalizar_texto(q['gab_disc_especifico']) in resp_esp):
                acertos_itens += 1
            if resp_class and (resp_class == normalizar_texto(q['gab_classificacao']) or resp_class in normalizar_texto(q['gab_classificacao']) or normalizar_texto(q['gab_classificacao']) in resp_class):
                acertos_itens += 1
                
        erros_itens = total_itens - acertos_itens
        nota_percentual = round((acertos_itens / total_itens) * 100, 1) if total_itens > 0 else 0
        novas_tentativas_usadas = user['tentativas_usadas'] + 1
        
        aprovado = user['aprovado']
        codigo_certificado = user['codigo_certificado']
        data_aprovacao = user['data_aprovacao']
        melhor_nota = max(user['melhor_nota'], nota_percentual)

        if nota_percentual >= 80.0:
            aprovado = 1
            if not codigo_certificado:
                codigo_certificado = f"PMS-{uuid.uuid4().hex[:8].upper()}"
                data_aprovacao = datetime.now().strftime("%d/%m/%Y às %H:%M")

        conn.execute('''
            UPDATE usuarios 
            SET tentativas_usadas = ?, aprovado = ?, melhor_nota = ?, 
                acertos_ultima = ?, erros_ultima = ?, codigo_certificado = ?, data_aprovacao = ?
            WHERE id = ?
        ''', (novas_tentativas_usadas, aprovado, melhor_nota, acertos_itens, erros_itens, codigo_certificado, data_aprovacao, user['id']))
        conn.commit()
        conn.close()
        
        if nota_percentual >= 80.0:
            flash(f'Parabéns! Você atingiu {nota_percentual}% ({acertos_itens}/{total_itens} critérios corretos) e está aprovado(a)!', 'success')
        else:
            flash(f'Você atingiu {nota_percentual}% ({acertos_itens} acertos e {erros_itens} erros nos critérios). O mínimo exigido é 80%.', 'error')
            
        return redirect(url_for('aluno_dashboard'))

    conn.close()
    return render_template('prova.html', questoes=questoes, user=user)

@app.route('/certificado')
@login_required
def certificado():
    conn = get_db()
    user = conn.execute("SELECT * FROM usuarios WHERE id = ?", (session['user_id'],)).fetchone()
    conn.close()
    
    if not user or user['aprovado'] == 0:
        flash('Certificado disponível apenas após aprovação com nota mínima de 80%.', 'error')
        return redirect(url_for('aluno_dashboard'))
        
    return render_template('certificado.html', user=user)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)