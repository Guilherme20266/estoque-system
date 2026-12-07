from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    redirect,
    session,
    url_for,
    flash,
    Response,
    send_file
)

from flask_sqlalchemy import SQLAlchemy

from datetime import (
    datetime,
    timedelta
)

from zoneinfo import ZoneInfo

from openpyxl import Workbook

from io import BytesIO

import io
import os
import json


app = Flask(__name__)

app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=20)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "teste123456789"
)
db_url = os.getenv("DATABASE_URL")

if db_url and db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

app.config['SQLALCHEMY_DATABASE_URI'] = db_url

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)


# ==========================
# NOTIFICACOES
# ==========================
class Notificacao(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )


    # TÍTULO
    titulo = db.Column(
        db.String(150),
        nullable=False
    )


    # MENSAGEM
    mensagem = db.Column(
        db.Text,
        nullable=False
    )


    # NÍVEL DE URGÊNCIA
    urgencia = db.Column(
        db.String(20),
        default="media"
    )


    # USUÁRIO QUE RECEBEU
    usuario_id = db.Column(
        db.Integer,
        db.ForeignKey('usuario.id'),
        nullable=False
    )


    # USUÁRIO QUE ENVIOU
    enviado_por = db.Column(
        db.String(100),
        nullable=True
    )


    # STATUS DA LEITURA
    lida = db.Column(
        db.Boolean,
        default=False
    )


    # QUEM LEU
    lida_por = db.Column(
        db.String(100),
        nullable=True
    )


    # DATA QUE FOI LIDA
    lida_em = db.Column(
        db.DateTime,
        nullable=True
    )


    # DATA DE CRIAÇÃO
    criada_em = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )



# ==========================
# ENVIAR NOTIFICACAO
# ==========================
@app.route('/enviar_notificacao', methods=['POST'])
def enviar_notificacao():

    if session.get('perfil') not in ['admin', 'operador']:
        return redirect('/menu')

    tipo_notificacao = request.form.get(
        'tipo_notificacao',
        'direta'
    )

    titulo = request.form.get(
        'titulo',
        ''
    ).strip()

    mensagem = request.form.get(
        'mensagem',
        ''
    ).strip()

    enviado_por = session.get('usuario')

    # ==========================
    # VALIDAÇÃO
    # ==========================

    if not titulo or not mensagem:
        flash(
            "Preencha o título e a mensagem!",
            "error"
        )
        return redirect('/notificacoes')


    # ==========================
    # ATUALIZAÇÃO DO SISTEMA
    # ==========================

    if tipo_notificacao == 'sistema':

        usuarios_destino = Usuario.query.filter(
            Usuario.usuario != enviado_por
        ).all()

        if not usuarios_destino:
            flash(
                "Não existem outros usuários para receber a notificação!",
                "error"
            )
            return redirect('/notificacoes')


        for usuario in usuarios_destino:

            notificacao = Notificacao(
                titulo=titulo,
                mensagem=mensagem,
                usuario_id=usuario.id,
                enviado_por=enviado_por,
                lida=False
            )

            db.session.add(notificacao)


        db.session.commit()

        flash(
            "📢 Atualização do sistema enviada para todos os usuários!",
            "success"
        )

        return redirect('/notificacoes')


    # ==========================
    # NOTIFICAÇÃO DIRETA
    # ==========================

    usuario_id = request.form.get('usuario_id')

    if not usuario_id:
        flash(
            "Selecione um usuário!",
            "error"
        )
        return redirect('/notificacoes')


    try:

        usuario_id = int(usuario_id)

    except (ValueError, TypeError):

        flash(
            "Usuário inválido!",
            "error"
        )

        return redirect('/notificacoes')


    usuario_destino = Usuario.query.get(usuario_id)

    if not usuario_destino:

        flash(
            "Usuário não encontrado!",
            "error"
        )

        return redirect('/notificacoes')


    notificacao = Notificacao(
        titulo=titulo,
        mensagem=mensagem,
        usuario_id=usuario_destino.id,
        enviado_por=enviado_por,
        lida=False
    )

    db.session.add(notificacao)

    db.session.commit()


    flash(
        "🔔 Notificação enviada com sucesso!",
        "success"
    )

    return redirect('/notificacoes')



# ==========================
# CENTRAL DE NOTIFICAÇÕES
# ==========================
@app.route('/notificacoes')
def notificacoes():

    if 'usuario_id' not in session:
        return redirect('/')

    usuario_id = session.get('usuario_id')
    usuario = session.get('usuario')
    perfil = session.get('perfil')

    # ==========================
    # BUSCAR NOTIFICAÇÕES
    # ==========================

    if perfil in ['admin', 'operador']:

        lista = Notificacao.query.filter(
            db.or_(
                Notificacao.usuario_id == usuario_id,
                Notificacao.enviado_por == usuario
            )
        ).order_by(
            Notificacao.id.desc()
        ).all()

    else:

        lista = Notificacao.query.filter_by(
            usuario_id=usuario_id
        ).order_by(
            Notificacao.id.desc()
        ).all()

    # ==========================
    # MARCAR COMO LIDA
    # ==========================

    agora = datetime.now(
        ZoneInfo("America/Sao_Paulo")
    )

    alterou = False

    for n in lista:

        # Só quem recebeu pode marcar como lida
        if n.usuario_id == usuario_id and not n.lida:

            n.lida = True
            n.lida_por = usuario
            n.lida_em = agora

            alterou = True

    if alterou:
        db.session.commit()

    # ==========================
    # PERMISSÃO PARA ENVIAR
    # ==========================

    pode_criar = perfil in [
        'admin',
        'operador'
    ]

    # ==========================
    # USUÁRIOS PARA NOTIFICAÇÃO DIRETA
    # ==========================

    usuarios = []

    if pode_criar:

        usuarios = Usuario.query.filter(
            Usuario.usuario != usuario
        ).order_by(
            Usuario.usuario.asc()
        ).all()

    # ==========================
    # TELA
    # ==========================

    return render_template(
        'notificacoes.html',
        notificacoes=lista,
        pode_criar=pode_criar,
        usuarios=usuarios,
        perfil=perfil
    )


# ==========================
# LIMPAR TODAS AS NOTIFICAÇÕES
# ==========================
@app.route('/limpar-notificacoes', methods=['POST'])
def limpar_notificacoes():

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    try:

        Notificacao.query.delete(
            synchronize_session=False
        )

        db.session.commit()

        flash(
            "🗑 Todas as notificações foram apagadas!",
            "success"
        )

    except Exception as e:

        db.session.rollback()

        flash(
            f"Erro ao apagar notificações: {str(e)}",
            "error"
        )

    return redirect('/notificacoes')

    
    # ==========================
    # MARCAR COMO LIDA
    # ==========================

    agora = datetime.now(
        ZoneInfo("America/Sao_Paulo")
    )

    alterou = False

    for n in lista:

        # Só quem recebeu pode marcar como lida

        if n.usuario_id == usuario_id and not n.lida:

            n.lida = True
            n.lida_por = usuario
            n.lida_em = agora

            alterou = True

    if alterou:
        db.session.commit()

    # ==========================
    # PERMISSÃO PARA ENVIAR
    # ==========================

    pode_criar = perfil in [
        'admin',
        'operador'
    ]

    # ==========================
    # USUÁRIOS PARA NOTIFICAÇÃO DIRETA
    # ==========================

    usuarios = []

    if pode_criar:

        usuarios = Usuario.query.filter(
            Usuario.usuario != usuario
        ).order_by(
            Usuario.usuario.asc()
        ).all()

    # ==========================
    # TELA
    # ==========================

    return render_template(
        'notificacoes.html',
        notificacoes=lista,
        pode_criar=pode_criar,
        usuarios=usuarios,
        perfil=perfil
    )


# ==========================
# PRODUTOS
# ==========================
class Produto(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    codigo = db.Column(db.String(50))
    nome = db.Column(db.String(200), nullable=False)

    quantidade = db.Column(db.Integer, default=0)

    validade = db.Column(db.String(20))

    endereco = db.Column(
        db.String(20),
        nullable=False
     )


# ==========================
# CatalogoProduto
# ==========================
class CatalogoProduto(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    codigo = db.Column(
        db.String(50),
        unique=True,
        nullable=False
    )

    nome = db.Column(
        db.String(200),
        nullable=False
    )


# ==========================
# HISTÓRICO
# ==========================
class Historico(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    data = db.Column(db.String(30))
    usuario = db.Column(db.String(100))

    acao = db.Column(db.String(50))
    produto = db.Column(db.String(200))
    quantidade = db.Column(db.Integer)

    origem = db.Column(db.String(255))
    destino = db.Column(db.String(255))

    # ==========================
# USUÁRIOS
# ==========================
class Usuario(db.Model):

    id = db.Column(db.Integer, primary_key=True)

    usuario = db.Column(
        db.String(100),
        unique=True,
        nullable=False
    )

    senha = db.Column(
        db.String(100),
        nullable=False
    )

    perfil = db.Column(
        db.String(20),
        nullable=False
    )

    notificacoes = db.relationship(
        'Notificacao',
         backref='usuario',
         lazy=True
    )


# ==========================
# SOLICITAÇÕES
# ==========================
class Solicitacao(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    produto = db.Column(
        db.String(200),
        nullable=False
    )

    quantidade = db.Column(
        db.Integer,
        nullable=False
    )

    tipo = db.Column(
        db.String(30),
        nullable=False
    )

    observacao = db.Column(
        db.Text
    )

    status = db.Column(
        db.String(30),
        default="PENDENTE"
    )

    solicitante = db.Column(
        db.String(100),
        nullable=False
    )

    operador = db.Column(
        db.String(100),
        default=""
    )

    assumida_em = db.Column(
        db.String(30),
        default=""
    )

    data = db.Column(
        db.String(30),
        nullable=False
    )

    finalizado_em = db.Column(
        db.String(30),
        default=""
    )


# ==========================
# FUNÇÕES
# ==========================

def logado():
    return session.get('usuario')


def admin():
    return session.get('perfil') == 'admin'


def admin_ou_operador():
    return session.get('perfil') in ['admin', 'operador']


def pode_separacao():
    return session.get('perfil') in ['admin', 'operador', 'separacao']


def pode_consultar():
    return session.get('perfil') in ['admin', 'operador', 'separacao', 'consulta']
    
def calcular_status(validade):

    try:

        # Data de hoje no horário de São Paulo
        hoje = datetime.now(
            ZoneInfo("America/Sao_Paulo")
        ).date()

        # Converte a validade para data
        data_validade = datetime.strptime(
            validade,
            "%d/%m/%Y"
        ).date()

        # Calcula a diferença em dias
        dias = (data_validade - hoje).days

        # ⚫ VENCIDO
        if dias < 0:
            return "VENCIDO", 1

        # 🔴 URGENTE - até 2 meses
        elif dias <= 60:
            return "URGENTE", 2

        # 🟡 ATENÇÃO - de 3 até 5 meses
        elif dias <= 150:
            return "ATENCAO", 3

        # 🟢 NORMAL - mais de 5 meses
        else:
            return "OK", 4

    except:

        return "SEM_DATA", 5

@app.route('/buscar-produto/<codigo>')
def buscar_produto(codigo):

    produto = CatalogoProduto.query.filter_by(
        codigo=codigo
    ).first()

    if produto:
        return jsonify({
            "encontrado": True,
            "nome": produto.nome
        })

    return jsonify({
        "encontrado": False
    })


# ==========================
# MENU
# ==========================
@app.route('/')
def login():

    if session.get('usuario'):
        return redirect('/menu')

    return render_template('login.html')


@app.route('/menu')
def menu():

    if not session.get('usuario'):
        return redirect('/')


    perfil = session.get("perfil")


    # ==========================
    # CONTADOR SOLICITAÇÕES
    # ==========================
    total_solicitacoes = Solicitacao.query.filter_by(
        status="PENDENTE"
    ).count()



    # ==========================
    # CONTADOR NOTIFICAÇÕES
    # ==========================
    total_notificacoes = 0

    if session.get('usuario_id'):

        total_notificacoes = Notificacao.query.filter_by(
            usuario_id=session.get('usuario_id'),
            lida=False
        ).count()



    return render_template(
        'menu.html',
        usuario=session.get('usuario'),
        perfil=perfil,
        total_solicitacoes=total_solicitacoes,
        total_notificacoes=total_notificacoes
    )

@app.route('/entrar', methods=['POST'])
def entrar():

    usuario = request.form['usuario']
    senha = request.form['senha']

    user = Usuario.query.filter_by(
        usuario=usuario,
        senha=senha
    ).first()


    if not user:
        return redirect('/')


    session.permanent = True

    session['usuario'] = user.usuario
    session['perfil'] = user.perfil
    session['usuario_id'] = user.id   # necessário para notificações


    return redirect('/menu')

@app.route('/logout')
def logout():

    session.clear()

    return redirect('/')


# ==========================
# CADASTRAR
# ==========================
@app.route('/cadastrar', methods=['GET', 'POST'])
def cadastrar():

    if not pode_separacao():
        return redirect('/menu')

    if request.method == 'POST':

        # ==========================
        # PEGAR E LIMPAR OS CAMPOS
        # ==========================

        rua = request.form.get("rua", "").strip()
        coluna = request.form.get("coluna", "").strip()
        nivel = request.form.get("nivel", "").strip()
        validade = request.form.get("validade", "").strip()
        nome = request.form.get("nome", "").strip()
        codigo = request.form.get("codigo", "").strip()

        # ==========================
        # VALIDAÇÃO DA DATA
        # ==========================

        if not validade:
            return redirect('/cadastrar?erro=validade')

        try:
            data_validade = datetime.strptime(
                validade,
                "%d/%m/%Y"
            ).date()

            hoje = datetime.now(
                ZoneInfo("America/Sao_Paulo")
            ).date()

            if data_validade < hoje:
                return redirect('/cadastrar?erro=validade')

        except ValueError:
            return redirect('/cadastrar?erro=validade')
        
        # ==========================
        # VALIDAÇÃO DA RUA
        # ==========================

        if not rua:
            return redirect('/cadastrar?erro=endereco')

        # ==========================
        # ENDEREÇO
        # ==========================

        # Se for Laje, usa apenas o nome da laje
        if rua.startswith("Laje"):

            endereco = rua.replace(" ", "-")

        else:

            # Rua normal precisa obrigatoriamente
            # de coluna e nível
            if not coluna or not nivel:
                return redirect('/cadastrar?erro=endereco')

            endereco = f"{rua}-{coluna}-{nivel}"

            # ==========================
            # VERIFICAR ENDEREÇO DUPLICADO
            # ==========================

            existe = Produto.query.filter_by(
                endereco=endereco
            ).first()

            if existe:
                return redirect('/cadastrar?erro=endereco')

        # ==========================
        # VALIDAÇÃO DE QUANTIDADE
        # ==========================

        try:
            quantidade = int(request.form.get("quantidade", ""))
        except (ValueError, TypeError):
            return redirect('/cadastrar?erro=quantidade')

        if quantidade < 1 or quantidade > 1000:
            return redirect('/cadastrar?erro=quantidade')

        # ==========================
        # SALVAR NO CATÁLOGO
        # ==========================

        catalogo = CatalogoProduto.query.filter_by(
            codigo=codigo
        ).first()

        if not catalogo:

            catalogo = CatalogoProduto(
                codigo=codigo,
                nome=nome
            )

            db.session.add(catalogo)

        # ==========================
        # CRIAR PRODUTO
        # ==========================

        produto = Produto(
            codigo=codigo,
            nome=nome,
            quantidade=quantidade,
            validade=validade,
            endereco=endereco
        )

        db.session.add(produto)

        # ==========================
        # HISTÓRICO
        # ==========================

        historico = Historico(
            data=datetime.now(
                ZoneInfo("America/Sao_Paulo")
            ).strftime("%d/%m/%Y %H:%M"),
            usuario=session.get('usuario'),
            acao="CADASTRO",
            produto=produto.nome,
            quantidade=quantidade,
            origem="-",
            destino=endereco
        )

        db.session.add(historico)

        # ==========================
        # SALVAR
        # ==========================

        db.session.commit()

        return redirect('/cadastrar?sucesso=1')

    return render_template('cadastrar.html')

# ==========================
# INVENTÁRIO
# ==========================
@app.route('/inventario')
def inventario():

    if session.get('perfil') not in ['admin', 'operador', 'separacao']:
        return redirect('/menu')

    produtos = Produto.query.all()

    lista = []

    for produto in produtos:

        status, prioridade = calcular_status(
            produto.validade
        )

        lista.append({
            "produto": produto,
            "status": status,
            "prioridade": prioridade
        })

    lista.sort(key=lambda x: x["prioridade"])

    return render_template(
        'inventario.html',
        lista=lista
    )

# ==========================
# EDITAR PRODUTO
# ==========================
@app.route('/editar/<int:id>', methods=['GET', 'POST'])
def editar(id):

    if session.get('perfil') not in ['admin', 'operador', 'separacao']:
        return redirect('/menu')

    produto = Produto.query.get_or_404(id)

    if request.method == 'POST':

        nome_antigo = produto.nome
        codigo_antigo = produto.codigo
        quantidade_antiga = produto.quantidade
        validade_antiga = produto.validade

        novo_nome = request.form['nome']
        novo_codigo = request.form['codigo']
        nova_quantidade = request.form['quantidade']
        nova_validade = request.form['validade']

        # ==========================
        # VALIDAÇÃO DA QUANTIDADE
        # ==========================

        try:
            nova_quantidade = int(nova_quantidade)
        except (ValueError, TypeError):
            flash("Quantidade inválida!", "error")
            return redirect(f'/editar/{id}')

        if nova_quantidade < 1 or nova_quantidade > 1000:
            flash("A quantidade deve estar entre 1 e 1000!", "error")
            return redirect(f'/editar/{id}')

        # ==========================
        # ATUALIZA PRODUTO
        # ==========================

        produto.nome = novo_nome
        produto.codigo = novo_codigo
        produto.quantidade = nova_quantidade
        produto.validade = nova_validade

        # ==========================
        # ATUALIZA CATÁLOGO
        # ==========================

        catalogo = CatalogoProduto.query.filter_by(
            codigo=novo_codigo
        ).first()

        if catalogo:
            catalogo.nome = novo_nome

        # ==========================
        # HISTÓRICO
        # ==========================

        historico = Historico(
            data=datetime.now(
                ZoneInfo("America/Sao_Paulo")
            ).strftime("%d/%m/%Y %H:%M"),

            usuario=session.get('usuario'),

            acao="EDITAR",

            produto=novo_nome,

            quantidade=nova_quantidade,

            origem=(
                f"{nome_antigo} | "
                f"{codigo_antigo} | "
                f"Quantidade: {quantidade_antiga} | "
                f"{validade_antiga}"
            ),

            destino=(
                f"{novo_nome} | "
                f"{novo_codigo} | "
                f"Quantidade: {nova_quantidade} | "
                f"{nova_validade}"
            )
        )

        db.session.add(historico)

        db.session.commit()

        flash(
            "Produto editado com sucesso!",
            "success"
        )

        return redirect('/inventario')

    return render_template(
        'editar.html',
        produto=produto
    )


# ==========================
# SEPARACAO
# ==========================
@app.route('/separacao', methods=['GET', 'POST'])
def separacao():

    if not pode_separacao():
        return redirect('/menu')

    busca = request.args.get("busca", "")
    produto_id_url = request.args.get("produto_id")

    produtos = Produto.query.all()

    produto_selecionado = None

    if produto_id_url:
        produto_selecionado = Produto.query.get(produto_id_url)

    if produto_selecionado:
        produtos = [produto_selecionado]

    if busca:
        produtos = [
            p for p in produtos
            if busca.lower() in p.nome.lower()
            or busca.lower() in p.codigo.lower()
            or busca.lower() in p.endereco.lower()
        ]

    if request.method == 'POST':

        produto_id = request.form.get('produto_id') or request.args.get('produto_id')
        produto = Produto.query.get(produto_id)

        if not produto:
            return redirect('/separacao')

        acao = request.form['acao']
        quantidade = int(request.form['quantidade'])

        # ==========================
        # ENTRADA
        # ==========================
        if acao == "entrada":

            produto.quantidade += quantidade

            db.session.add(Historico(
                data=datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M"),
                usuario=session.get('usuario'),
                acao="ENTRADA",
                produto=produto.nome,
                quantidade=quantidade,
                origem=produto.endereco,
                destino=produto.endereco
            ))

            db.session.commit()

            flash(f"✔ Entrada: +{quantidade} unidades em {produto.endereco}", "success")

            return redirect('/separacao?produto_id=' + str(produto.id))

        # ==========================
        # SAÍDA
        # ==========================
        if acao == "saida":

            produto.quantidade -= quantidade

            db.session.add(Historico(
                data=datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M"),
                usuario=session.get('usuario'),
                acao="SAIDA",
                produto=produto.nome,
                quantidade=quantidade,
                origem=produto.endereco,
                destino="-"
            ))

            # 🔥 SE ZEROU OU MENOR QUE ZERO
            if produto.quantidade <= 0:

                nome = produto.nome
                endereco = produto.endereco

                db.session.delete(produto)
                db.session.commit()

                flash(f"🚨 ESTOQUE ZERADO: {nome} removido do endereço {endereco}", "error")

                return redirect('/separacao')

            db.session.commit()

            flash(f"✔ Saída: -{quantidade} unidades de {produto.endereco}", "success")

            return redirect('/separacao?produto_id=' + str(produto.id))

    return render_template(
        'separacao.html',
        produtos=produtos,
        busca=busca,
        produto_selecionado=produto_selecionado
    )
# ==========================
# TRANSFERÊNCIA
# ==========================
@app.route('/transferencia', methods=['GET', 'POST'])
def transferencia():

    if session.get('perfil') not in ['admin', 'operador', 'separacao']:
        return redirect('/menu')

    busca = request.args.get("busca", "")
    produto_id_url = request.args.get("produto_id")

    produtos = Produto.query.all()

    produto_selecionado = None

    if produto_id_url:
        produto_selecionado = Produto.query.get(produto_id_url)

    # 🔥 trava no produto se veio da tela anterior
    if produto_selecionado:
        produtos = [produto_selecionado]

    if busca:

        produtos = [
            p for p in produtos
            if busca.lower() in p.nome.lower()
            or busca.lower() in p.codigo.lower()
            or busca.lower() in p.endereco.lower()
        ]

    if request.method == 'POST':

        produto_id = request.form.get('produto_id') or request.args.get('produto_id')

        produto = Produto.query.get(produto_id)

        if not produto:
            return redirect('/transferencia')

        novo_endereco = request.form['novo_endereco']

        existe = Produto.query.filter_by(endereco=novo_endereco).first()

        if existe:
            flash("Endereço já está ocupado", "error")
            return redirect('/transferencia')

        endereco_antigo = produto.endereco
        produto.endereco = novo_endereco

        db.session.add(Historico(
            data=datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M"),
            usuario=session.get('usuario'),
            acao="TRANSFERENCIA",
            produto=produto.nome,
            quantidade=produto.quantidade,
            origem=endereco_antigo,
            destino=novo_endereco
        ))

        db.session.commit()

        flash(f"✔ Transferência realizada com sucesso. Novo endereço: {novo_endereco}", "success")

        return redirect('/transferencia?produto_id=' + str(produto.id))

    return render_template(
        'transferencia.html',
        produtos=produtos,
        busca=busca,
        produto_selecionado=produto_selecionado
    )
# ==========================
# HISTÓRICO
# ==========================
@app.route('/historico')
def historico():

    if not admin():
        return redirect('/menu')

    busca = request.args.get('busca', '')

    registros = Historico.query.order_by(
        Historico.id.desc()
    ).all()

    if busca:

        registros = [

            r for r in registros

            if busca.lower() in (r.usuario or '').lower()
            or busca.lower() in (r.produto or '').lower()
            or busca.lower() in (r.data or '').lower()
            or busca.lower() in (r.origem or '').lower()
            or busca.lower() in (r.destino or '').lower()

        ]

    return render_template(
        'historico.html',
        registros=registros,
        busca=busca
    )

# ==========================
# EXPORTAR HISTÓRICO EXCEL
# ==========================

@app.route('/exportar-historico')
def exportar_historico():

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    historico = Historico.query.order_by(Historico.id.desc()).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Historico"

    ws.append(["Data", "Usuário", "Ação", "Produto", "Quantidade", "Origem", "Destino"])

    for h in historico:
        ws.append([
            h.data,
            h.usuario,
            h.acao,
            h.produto,
            h.quantidade,
            h.origem,
            h.destino
        ])

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    return Response(
        output.read(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": "attachment; filename=historico.xlsx"
        }
    )

# ==========================
# CONSULTA
# ==========================
@app.route('/consulta')
def consulta():

    if not logado():
        return redirect('/')

    busca = request.args.get('busca', '')

    produtos = Produto.query.all()

    if busca:
        produtos = [
            p for p in produtos
            if busca.lower() in p.nome.lower()
            or busca.lower() in p.codigo.lower()
            or busca.lower() in p.endereco.lower()
        ]

    lista = []

    for produto in produtos:
        status, prioridade = calcular_status(produto.validade)

        lista.append({
            "produto": produto,
            "status": status,
            "prioridade": prioridade
        })

    # ==========================================
    # ORDENAR PELA VALIDADE MAIS PRÓXIMA
    # ==========================================

    def ordenar_validade(item):

        try:
            data = datetime.strptime(
                item["produto"].validade,
                "%d/%m/%Y"
            ).date()

            return (0, data, item["produto"].id)

        except (ValueError, TypeError):

            return (1, datetime.max.date(), item["produto"].id)


    lista.sort(key=ordenar_validade)

    # ==========================
    # HISTÓRICO DE CONSULTA
    # ==========================
    if busca and len(produtos) > 0:

        db.session.add(Historico(
            data=datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M"),
            usuario=session.get('usuario'),
            acao="CONSULTA",
            produto=busca,
            quantidade=len(produtos),
            origem="-",
            destino="-"
        ))

        db.session.commit()

    return render_template(
        'consulta.html',
        lista=lista,
        busca=busca
    )

# ==========================
# EXPORTAR EXCEL - CONSULTA
# ==========================
@app.route('/exportar-consulta')
def exportar_consulta():

    if not logado():
        return redirect('/')

    busca = request.args.get('busca', '')

    produtos = Produto.query.all()

    if busca:
        produtos = [
            p for p in produtos
            if busca.lower() in p.nome.lower()
            or busca.lower() in p.codigo.lower()
            or busca.lower() in p.endereco.lower()
        ]

    # ==========================================
    # ESTRUTURA DOS ENDEREÇOS
    # ==========================================

    estrutura = {
        "A": (60, 5),
        "B": (70, 5),
        "C": (80, 5),
        "D": (80, 5),
        "E": (44, 5),
        "F": (44, 5),
        "G": (46, 6)
    }

    todos_enderecos = []

    for rua, (total_colunas, total_niveis) in estrutura.items():

        for coluna in range(1, total_colunas + 1):

            # COMEÇA NO NÍVEL 2
            for nivel in range(2, total_niveis + 1):

                endereco = f"{rua}-{coluna:02d}-{nivel:02d}"

                todos_enderecos.append(endereco)

    # ==========================================
    # PRODUTOS POR ENDEREÇO
    # ==========================================

    produtos_por_endereco = {}

    for p in produtos:

        # Normaliza o endereço para comparação
        partes = p.endereco.split("-")

        if len(partes) == 3:

            rua = partes[0]

            try:
                coluna = int(partes[1])
                nivel = int(partes[2])

                endereco_formatado = (
                    f"{rua}-{coluna:02d}-{nivel:02d}"
                )

                produtos_por_endereco[endereco_formatado] = p

            except ValueError:
                pass

        else:
            produtos_por_endereco[p.endereco] = p

    # ==========================================
    # CRIA EXCEL
    # ==========================================

    wb = Workbook()
    ws = wb.active
    ws.title = "Consulta"

    ws.append([
        "PRODUTO",
        "CÓDIGO",
        "QUANTIDADE",
        "VALIDADE",
        "ENDEREÇO"
    ])

    # ==========================================
    # EXPORTA ENDEREÇOS
    # ==========================================

    for endereco in todos_enderecos:

        produto = produtos_por_endereco.get(endereco)

        if produto:

            ws.append([
                produto.nome,
                produto.codigo,
                produto.quantidade,
                produto.validade,
                endereco
            ])

        else:

            ws.append([
                "VAZIO",
                "-",
                "-",
                "-",
                endereco
            ])

    # ==========================================
    # ADICIONA LAJES
    # ==========================================

    lajes = [
        p for p in produtos
        if p.endereco.startswith("Laje-")
    ]

    for produto in lajes:

        ws.append([
            produto.nome,
            produto.codigo,
            produto.quantidade,
            produto.validade,
            produto.endereco
        ])

    # ==========================================
    # GERA ARQUIVO
    # ==========================================

    output = BytesIO()

    wb.save(output)
    output.seek(0)

    return Response(
        output.read(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": "attachment; filename=consulta.xlsx"
        }
    )

@app.route('/excluir/<int:id>')
def excluir(id):

    produto = Produto.query.get_or_404(id)

    historico = Historico(
        data=datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M"),
        usuario=session.get('usuario'),
        acao="EXCLUSAO",
        produto=produto.nome,
        quantidade=produto.quantidade,
        origem=produto.endereco,
        destino="-"
    )

    db.session.add(historico)
    db.session.delete(produto)
    db.session.commit()

    flash("Produto excluído com sucesso!", "success")

    return redirect('/inventario')
# ==========================
# ADMINISTRAÇÃO
# ==========================
@app.route('/administracao')
def administracao():

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    # ==========================
    # ESTATÍSTICAS GERAIS
    # ==========================
    total_produtos = Produto.query.count()
    total_enderecos = Produto.query.count()
    total_usuarios = Usuario.query.count()

    produtos_urgentes = sum(
        1 for p in Produto.query.all()
        if calcular_status(p.validade)[0] == "URGENTE"
    )

    ultimo_historico = Historico.query.order_by(
        Historico.id.desc()
    ).first()

    # ==========================
    # MASTER
    # ==========================
    master = Usuario.query.filter_by(
        usuario="Guilherme$"
    ).first()

    # ==========================
    # USUÁRIOS (SEM MASTER)
    # ==========================
    usuarios = Usuario.query.filter(
        Usuario.usuario != "Guilherme$"
    ).order_by(
        Usuario.usuario.asc()
    ).all()

    # ==========================
    # DEBUG (opcional)
    # ==========================
    for u in usuarios:
        print(
            "ID:", u.id,
            "USUARIO:", u.usuario,
            "PERFIL:", u.perfil
        )

    # ==========================
    # RENDER
    # ==========================
    return render_template(
        'administracao.html',
        total_produtos=total_produtos,
        total_enderecos=total_enderecos,
        total_usuarios=total_usuarios,
        produtos_urgentes=produtos_urgentes,
        usuarios=usuarios,
        master=master
    )

@app.route('/criar-usuario', methods=['POST'])
def criar_usuario():

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    usuario = request.form['usuario']
    senha = request.form['senha']
    perfil = request.form['perfil']

    existe = Usuario.query.filter_by(
        usuario=usuario
    ).first()

    if existe:
        return redirect('/administracao')

    novo = Usuario(
        usuario=usuario,
        senha=senha,
        perfil=perfil
    )

    db.session.add(novo)
    db.session.commit()

    return redirect('/administracao')


@app.route('/excluir-usuario/<int:id>')
def excluir_usuario(id):

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    usuario = Usuario.query.get_or_404(id)

    # bloqueia o master
    if usuario.usuario == "Guilherme$":
        return redirect('/administracao')

    db.session.delete(usuario)
    db.session.commit()

    return redirect('/administracao')

@app.route('/editar-usuario/<int:id>', methods=['GET', 'POST'])
def editar_usuario(id):

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    usuario = Usuario.query.get_or_404(id)

    if request.method == 'POST':

        nova_senha = request.form['senha']
        novo_perfil = request.form['perfil']

        usuario.senha = nova_senha
        usuario.perfil = novo_perfil

        db.session.commit()

        return redirect('/administracao')

    return render_template('editar_usuario.html', usuario=usuario)

# ==========================
# CATÁLOGO DE PRODUTOS
# ==========================
@app.route('/catalogo')
def catalogo():

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    busca = request.args.get('busca', '')

    produtos = CatalogoProduto.query.order_by(
        CatalogoProduto.nome.asc()
    ).all()

    if busca:
        produtos = [
            p for p in produtos
            if busca.lower() in p.nome.lower()
            or busca.lower() in p.codigo.lower()
        ]

    return render_template(
        'catalogo.html',
        produtos=produtos,
        busca=busca
    )

# ==========================
# EDITAR CATÁLOGO
# ==========================
@app.route('/editar-catalogo/<int:id>', methods=['GET', 'POST'])
def editar_catalogo(id):

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    catalogo = CatalogoProduto.query.get_or_404(id)

    if request.method == 'POST':

        novo_codigo = request.form.get('codigo', '').strip()
        novo_nome = request.form.get('nome', '').strip()

        if not novo_codigo or not novo_nome:
            return redirect(url_for('editar_catalogo', id=id, erro=1))

        try:
            codigo_antigo = catalogo.codigo

            # atualiza catálogo
            catalogo.codigo = novo_codigo
            catalogo.nome = novo_nome

            # atualiza produtos vinculados
            produtos = Produto.query.filter_by(codigo=codigo_antigo).all()

            for p in produtos:
                p.codigo = novo_codigo
                p.nome = novo_nome

            db.session.commit()

            return redirect(url_for('editar_catalogo', id=id, ok=1))

        except Exception:
            db.session.rollback()
            return redirect(url_for('editar_catalogo', id=id, erro=1))

    return render_template(
        'editar_catalogo.html',
        catalogo=catalogo,
        ok=request.args.get('ok'),
        erro=request.args.get('erro')
    )

@app.route('/excluir-catalogo/<int:id>')
def excluir_catalogo(id):

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    catalogo = CatalogoProduto.query.get_or_404(id)

    # remove produtos vinculados (opcional, mas recomendado)
    produtos = Produto.query.filter_by(codigo=catalogo.codigo).all()

    for p in produtos:
        db.session.delete(p)

    db.session.delete(catalogo)
    db.session.commit()

    return redirect('/catalogo')

@app.route('/limpar-historico', methods=['POST'])
def limpar_historico():

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    Historico.query.delete()
    db.session.commit()

    flash("Histórico apagado com sucesso!", "success")
    return redirect('/administracao')

# ==========================
# CRIAR BACKUP
# ==========================
@app.route('/criar-backup')
def criar_backup():

    if session.get('perfil') != 'admin':
        return redirect('/menu')

    backup = {

        "produtos": [
            {
                "codigo": p.codigo,
                "nome": p.nome,
                "quantidade": p.quantidade,
                "validade": p.validade,
                "endereco": p.endereco
            }
            for p in Produto.query.all()
        ],

        "catalogo": [
            {
                "codigo": c.codigo,
                "nome": c.nome
            }
            for c in CatalogoProduto.query.all()
        ],

        "historico": [
            {
                "data": h.data,
                "usuario": h.usuario,
                "acao": h.acao,
                "produto": h.produto,
                "quantidade": h.quantidade,
                "origem": h.origem,
                "destino": h.destino
            }
            for h in Historico.query.all()
        ],

        "usuarios": [
            {
                "usuario": u.usuario,
                "senha": u.senha,
                "perfil": u.perfil
            }
            for u in Usuario.query.all()
        ]

    }


    pasta = "backups"

    os.makedirs(
        pasta,
        exist_ok=True
    )


    nome_arquivo = datetime.now(
        ZoneInfo("America/Sao_Paulo")
    ).strftime(
        "backup_%Y%m%d_%H%M%S.json"
    )


    caminho = os.path.join(
        pasta,
        nome_arquivo
    )


    with open(
        caminho,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            backup,
            f,
            ensure_ascii=False,
            indent=4
        )


    return send_file(
        caminho,
        as_attachment=True,
        download_name=nome_arquivo
    )



# ==========================
# BAIXAR ÚLTIMO BACKUP
# ==========================
@app.route('/baixar-backup')
def baixar_backup():

    if session.get('perfil') != 'admin':
        return redirect('/menu')


    pasta = "backups"


    if not os.path.exists(pasta):
        flash(
            "Nenhum backup encontrado.",
            "error"
        )
        return redirect('/administracao')


    arquivos = sorted(
        os.listdir(pasta),
        reverse=True
    )


    if not arquivos:
        flash(
            "Nenhum backup encontrado.",
            "error"
        )
        return redirect('/administracao')


    ultimo = os.path.join(
        pasta,
        arquivos[0]
    )


    return send_file(
        ultimo,
        as_attachment=True,
        download_name=arquivos[0]
    )



# ==========================
# BACKUP AUTOMÁTICO
# ==========================
@app.route('/backup-automatico')
def backup_automatico():

    chave = request.args.get("key")


    if chave != os.getenv("BACKUP_KEY"):
        return "Acesso negado", 403


    criar_backup()


    return "Backup executado com sucesso"

# ==========================
# SOLICITAÇÕES
# ==========================
@app.route('/solicitacoes')
def solicitacoes():

    if not logado():
        return redirect('/')

    perfil = session.get("perfil")
    usuario = session.get("usuario")

    # Todas as solicitações em ordem de criação
    # A mais antiga sempre aparece primeiro
    solicitacoes = (
        Solicitacao.query
        .order_by(Solicitacao.id.asc())
        .all()
    )

    return render_template(
        "solicitacoes.html",
        solicitacoes=solicitacoes,
        perfil=perfil,
        usuario=usuario
    )

# ==========================
# API CONTADOR SOLICITAÇÕES
# ==========================
@app.route("/api/solicitacoes/count")
def contar_solicitacoes():

    if not logado():
        return jsonify({
            "pendentes": 0,
            "andamento": 0,
            "concluidas": 0,
            "total": 0
        })

    # TODOS recebem os contadores gerais
    lista = Solicitacao.query.all()

    pendentes = 0
    andamento = 0
    concluidas = 0

    for s in lista:

        if s.status == "PENDENTE":
            pendentes += 1

        elif s.status == "EM ANDAMENTO":
            andamento += 1

        elif s.status in ["CONCLUIDO", "NAO ENCONTRADO"]:
            concluidas += 1

    return jsonify({
        "pendentes": pendentes,
        "andamento": andamento,
        "concluidas": concluidas,
        "total": len(lista)
    })

@app.route("/api/solicitacoes")
def api_solicitacoes():

    if not logado():
        return jsonify([])

    # Ordem original dos pedidos
    lista = (
        Solicitacao.query
        .order_by(Solicitacao.id.asc())
        .all()
    )

    return jsonify([
        {
            "id": s.id,
            "produto": s.produto,
            "quantidade": s.quantidade,
            "tipo": s.tipo,
            "solicitante": s.solicitante,
            "operador": s.operador,
            "status": s.status,
            "data": s.data,
            "observacao": s.observacao
        }
        for s in lista
    ])

# ==========================
# NOVA SOLICITAÇÃO
# ==========================
@app.route("/nova-solicitacao", methods=["GET", "POST"])
def nova_solicitacao():

    if not logado():

        if request.is_json:
            return jsonify({
                "sucesso": False,
                "mensagem": "Sessão expirada."
            }), 401

        return redirect("/")


    # ==========================
    # PERMISSÃO
    # ==========================

    if session.get("perfil") not in [
        "admin",
        "separacao",
        "consulta"
    ]:

        if request.is_json:
            return jsonify({
                "sucesso": False,
                "mensagem": "Você não tem permissão para solicitar."
            }), 403

        return redirect("/menu")


    # ==========================
    # POST
    # ==========================

    if request.method == "POST":

        # =====================================================
        # ENVIO PELO BOTÃO DA CONSULTA - JSON
        # =====================================================

        if request.is_json:

            dados = request.get_json() or {}

            produto_nome = str(
                dados.get("produto", "")
            ).strip()

            endereco = str(
                dados.get("endereco", "")
            ).strip()

            tipo = str(
                dados.get("tipo", "")
            ).strip()


            # ==========================
            # VALIDAÇÕES
            # ==========================

            if not produto_nome:

                return jsonify({
                    "sucesso": False,
                    "mensagem": "Produto não informado."
                }), 400


            if not endereco:

                return jsonify({
                    "sucesso": False,
                    "mensagem": "Endereço não informado."
                }), 400


            if tipo not in [
                "Pedido",
                "Abastecer"
            ]:

                return jsonify({
                    "sucesso": False,
                    "mensagem": "Tipo de solicitação inválido."
                }), 400


        # =====================================================
        # ENVIO PELO FORMULÁRIO ANTIGO
        # =====================================================

        else:

            produto_nome = request.form.get(
                "produto",
                ""
            ).strip()

            tipo = request.form.get(
                "tipo",
                "Pedido"
            ).strip()

            rua = request.form.get(
                "rua",
                ""
            ).strip()


            if not produto_nome:

                flash(
                    "Produto não informado!",
                    "error"
                )

                return redirect("/solicitacoes")


            if not rua:

                flash(
                    "Endereço não informado!",
                    "error"
                )

                return redirect("/solicitacoes")


            if tipo not in [
                "Pedido",
                "Abastecer"
            ]:

                tipo = "Pedido"


            # ==========================
            # MONTA ENDEREÇO
            # ==========================

            if rua.startswith("Laje"):

                endereco = rua.replace(
                    " ",
                    "-"
                )

            else:

                endereco = (
                    f"{rua}-"
                    f"{request.form.get('coluna', '').strip()}-"
                    f"{request.form.get('nivel', '').strip()}"
                )


        # =====================================================
        # IMPEDIR DUPLICAÇÃO PELO ENDEREÇO
        # =====================================================

        solicitacao_existente = Solicitacao.query.filter(
            Solicitacao.observacao == endereco,
            Solicitacao.status.in_([
                "PENDENTE",
                "EM ANDAMENTO"
            ])
        ).first()


        if solicitacao_existente:

            if request.is_json:

                return jsonify({
                    "sucesso": False,
                    "duplicada": True,
                    "mensagem": (
                        "Já existe uma solicitação "
                        "para este endereço."
                    )
                }), 409


            flash(
                "Já existe uma solicitação para este endereço!",
                "error"
            )

            return redirect("/solicitacoes")


        # =====================================================
        # CRIAR SOLICITAÇÃO
        # =====================================================

        nova = Solicitacao(

            produto=produto_nome,

            quantidade=1,

            # AGORA SALVA O TIPO ESCOLHIDO
            tipo=tipo,

            # O ENDEREÇO CONTINUA SENDO SALVO AQUI
            observacao=endereco,

            solicitante=session.get(
                "usuario"
            ),

            operador="",

            status="PENDENTE",

            data=datetime.now(
                ZoneInfo("America/Sao_Paulo")
            ).strftime(
                "%d/%m/%Y %H:%M"
            ),

            finalizado_em=""
        )


        db.session.add(nova)

        db.session.commit()


        # =====================================================
        # RESPOSTA PARA O JAVASCRIPT
        # =====================================================

        if request.is_json:

            return jsonify({

                "sucesso": True,

                "mensagem": (
                    f"Solicitação de {tipo.lower()} "
                    f"feita com sucesso!"
                ),

                "endereco": endereco,

                "tipo": tipo

            })


        # =====================================================
        # FORMULÁRIO NORMAL
        # =====================================================

        flash(
            "Solicitação enviada com sucesso!",
            "success"
        )

        return redirect("/solicitacoes")


    # =====================================================
    # GET
    # =====================================================

    return render_template(
        "nova_solicitacao.html"
    )

# ==========================
# EM ANDAMENTO
# ==========================
@app.route("/solicitacao/<int:id>/em-andamento", methods=["POST"])
def em_andamento(id):

    if not logado():
        return redirect("/")

    if session.get("perfil") not in ["admin", "operador"]:
        return redirect("/solicitacoes")

    solicitacao = Solicitacao.query.get_or_404(id)

    if solicitacao.status != "PENDENTE":
        flash(
            "Esta solicitação já foi assumida.",
            "error"
        )
        return redirect("/solicitacoes")

    solicitacao.status = "EM ANDAMENTO"
    solicitacao.operador = session.get("usuario")

    db.session.commit()

    flash(
        "Você assumiu esta solicitação.",
        "success"
    )

    return redirect("/solicitacoes")


# ==========================
# CONCLUIR SOLICITAÇÃO
# ==========================
@app.route('/solicitacao/<int:id>/concluir', methods=['POST'])
def concluir_solicitacao(id):

    if not admin_ou_operador():
        return redirect('/menu')

    solicitacao = Solicitacao.query.get_or_404(id)

    if (
        session.get("perfil") != "admin"
        and solicitacao.operador != session.get("usuario")
    ):
        flash(
            "Esta solicitação está em andamento por outro operador.",
            "error"
        )
        return redirect('/solicitacoes')

    # Procura o produto pelo endereço informado na solicitação
    produto = Produto.query.filter_by(
        endereco=solicitacao.observacao
    ).first()

    if produto:

        endereco = produto.endereco

        # Se for laje, mantém o produto no endereço
        if endereco.lower().startswith("laje"):

            mensagem = (
                f"✅ Solicitação concluída! "
                f"Produto da {endereco} mantido no estoque."
            )

        else:

            # Endereços normais são removidos
            db.session.delete(produto)

            mensagem = (
                f"✅ Solicitação concluída! "
                f"Endereço {endereco} limpo com sucesso."
            )

    else:

        mensagem = (
            f"ℹ️ Solicitação concluída! O endereço "
            f"{solicitacao.observacao} já estava vazio."
        )

    solicitacao.status = "CONCLUIDO"
    solicitacao.finalizado_em = datetime.now(
        ZoneInfo("America/Sao_Paulo")
    ).strftime("%d/%m/%Y %H:%M")

    db.session.add(
        Historico(
            data=datetime.now(
                ZoneInfo("America/Sao_Paulo")
            ).strftime("%d/%m/%Y %H:%M"),
            usuario=session.get('usuario'),
            acao="SOLICITACAO CONCLUIDA",
            produto=solicitacao.produto,
            quantidade=solicitacao.quantidade,
            origem=solicitacao.observacao,
            destino="ATENDIDA"
        )
    )

    db.session.commit()

    flash(
        mensagem,
        "success"
    )

    return redirect('/solicitacoes')


# ==========================
# NÃO ENCONTRADO
# ==========================
@app.route('/solicitacao/<int:id>/nao-encontrado', methods=['POST'])
def nao_encontrado(id):

    if not admin_ou_operador():
        return redirect('/menu')

    solicitacao = Solicitacao.query.get_or_404(id)

    if (
        session.get("perfil") != "admin"
        and solicitacao.operador != session.get("usuario")
    ):
        flash(
            "Esta solicitação está em andamento por outro operador.",
            "error"
        )
        return redirect('/solicitacoes')

    solicitacao.status = "NAO ENCONTRADO"

    solicitacao.finalizado_em = datetime.now(
        ZoneInfo("America/Sao_Paulo")
    ).strftime("%d/%m/%Y %H:%M")

    db.session.add(
        Historico(
            data=datetime.now(
                ZoneInfo("America/Sao_Paulo")
            ).strftime("%d/%m/%Y %H:%M"),
            usuario=session.get('usuario'),
            acao="SOLICITACAO NAO ENCONTRADA",
            produto=solicitacao.produto,
            quantidade=solicitacao.quantidade,
            origem="SOLICITAÇÃO",
            destino="NÃO LOCALIZADO"
        )
    )

    db.session.commit()

    flash(
        "Solicitação marcada como não encontrada!",
        "success"
    )

    return redirect('/solicitacoes')


# ==========================
# EXCLUIR TODAS
# ==========================
@app.route('/excluir-todas-solicitacoes', methods=['POST'])
def excluir_todas_solicitacoes():

    if session.get("perfil") != "admin":
        return redirect('/menu')

    Solicitacao.query.delete()

    db.session.commit()

    flash(
        "Todas as solicitações foram excluídas!",
        "success"
    )

    return redirect('/solicitacoes')


# ==========================
# EXCLUIR SOLICITAÇÃO
# ==========================
@app.route('/excluir-solicitacao/<int:id>', methods=['POST'])
def excluir_solicitacao(id):

    if session.get("perfil") != "admin":
        return redirect('/menu')

    solicitacao = Solicitacao.query.get_or_404(id)

    db.session.add(
        Historico(
            data=datetime.now(
                ZoneInfo("America/Sao_Paulo")
            ).strftime("%d/%m/%Y %H:%M"),
            usuario=session.get('usuario'),
            acao="EXCLUSAO SOLICITACAO",
            produto=solicitacao.produto,
            quantidade=solicitacao.quantidade,
            origem="SOLICITAÇÃO",
            destino="EXCLUIDA"
        )
    )

    db.session.delete(solicitacao)

    db.session.commit()

    flash(
        "Solicitação excluída com sucesso!",
        "success"
    )

    return redirect('/solicitacoes')

from sqlalchemy import text

with app.app_context():

    db.session.execute(text("""
        ALTER TABLE notificacao
        ADD COLUMN IF NOT EXISTS enviado_por VARCHAR(100)
    """))

    db.session.execute(text("""
        ALTER TABLE notificacao
        ADD COLUMN IF NOT EXISTS lida_por VARCHAR(100)
    """))

    db.session.execute(text("""
        ALTER TABLE notificacao
        ADD COLUMN IF NOT EXISTS lida_em TIMESTAMP
    """))

    db.session.execute(text("""
        ALTER TABLE notificacao
        ADD COLUMN IF NOT EXISTS criada_em TIMESTAMP
    """))

    try:
        db.session.execute(text("""
            ALTER TABLE produto
            DROP CONSTRAINT IF EXISTS produto_endereco_key;
        """))

    except Exception:
        db.session.rollback()

    db.session.commit()

    db.create_all()


if __name__ == '__main__':
    app.run()
