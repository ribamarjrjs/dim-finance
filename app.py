from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate
# Paginação customizada (compatível com Flask 3.0)
from markupsafe import Markup
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, date, timedelta
from dotenv import load_dotenv
from collections import defaultdict
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
from flask_mail import Mail, Message
from PIL import Image
import os
import uuid
import re
import logging
from logging.handlers import RotatingFileHandler
import sys

load_dotenv() # Carrega as variáveis do arquivo .env

app = Flask(__name__)

# ------------------------
# CONFIGURAÇÃO DE LOGGING
# ------------------------
# Criar diretório de logs se não existir
log_dir = 'logs'
os.makedirs(log_dir, exist_ok=True)

# Configurar formato de log estruturado
log_format = logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Handler para arquivo com rotação (máximo 10MB, mantém 5 backups)
file_handler = RotatingFileHandler(
    os.path.join(log_dir, 'app.log'),
    maxBytes=10 * 1024 * 1024,  # 10MB
    backupCount=5,
    encoding='utf-8'
)
file_handler.setFormatter(log_format)
file_handler.setLevel(logging.INFO)

# Handler para console (stderr)
console_handler = logging.StreamHandler(sys.stderr)
console_handler.setFormatter(log_format)

# Configurar nível de log baseado em ambiente
# Em produção, usar INFO. Em desenvolvimento, usar DEBUG
log_level = os.getenv('LOG_LEVEL', 'INFO').upper()
if app.debug:
    log_level = 'DEBUG'

# Configurar logger da aplicação
app.logger.setLevel(getattr(logging, log_level))
app.logger.addHandler(file_handler)
app.logger.addHandler(console_handler)

# Desabilitar logging do Werkzeug (muito verboso)
logging.getLogger('werkzeug').setLevel(logging.WARNING)

# Logger customizado para o módulo
logger = logging.getLogger(__name__)
logger.setLevel(getattr(logging, log_level))
logger.addHandler(file_handler)
logger.addHandler(console_handler)

logger.info("=" * 60)
logger.info("Aplicação Dim Finance iniciada")
logger.info(f"Nível de log: {log_level}")
logger.info("=" * 60)
app.secret_key = os.getenv("SECRET_KEY")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///dimfinance.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5MB max file size
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)

# Configuração CSRF Protection
app.config['WTF_CSRF_ENABLED'] = True
app.config['WTF_CSRF_TIME_LIMIT'] = None
csrf = CSRFProtect(app)

# Configuração Rate Limiting
limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=["200 per day", "50 per hour"],
    storage_uri="memory://"
)

# Configuração do Flask-Mail
app.config['MAIL_SERVER'] = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.getenv('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME')
app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD')
app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_DEFAULT_SENDER', app.config['MAIL_USERNAME'])
mail = Mail(app)

# Criar diretório de uploads se não existir
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)
migrate = Migrate(app, db)

# Configuração para recuperação de senha
serializer = URLSafeTimedSerializer(app.secret_key)

# ------------------------
# MODELOS
# ------------------------
class Meta(db.Model):
    __table_args__ = (
        db.Index('idx_meta_user_status', 'user_id', 'status'),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    nome = db.Column(db.String(100), nullable=False)
    valor_objetivo = db.Column(db.Float, nullable=False)
    valor_atual = db.Column(db.Float, default=0.0, nullable=False)
    data_limite = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(20), default='ativa', nullable=False, index=True) # ativa, concluida
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ------------------------
# MODELOS
# ------------------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    senha_hash = db.Column(db.String(200), nullable=False)
    foto_perfil = db.Column(db.String(200), nullable=True)  # Caminho da foto
    
    # Relacionamentos
    transacoes = db.relationship("Transacao", backref="usuario", lazy=True, cascade="all, delete-orphan")
    contas_pagar = db.relationship("ContaPagar", backref="usuario", lazy=True, cascade="all, delete-orphan")
    valores_receber = db.relationship("ValorReceber", backref="usuario", lazy=True, cascade="all, delete-orphan")
    metas = db.relationship("Meta", backref="usuario", lazy=True, cascade="all, delete-orphan")

    def set_password(self, senha):
        self.senha_hash = generate_password_hash(senha)

    def check_password(self, senha):
        return check_password_hash(self.senha_hash, senha)
    


class Transacao(db.Model):
    __table_args__ = (
        db.Index('idx_transacao_user_tipo_data', 'user_id', 'tipo', 'data'),
        db.Index('idx_transacao_user_data', 'user_id', 'data'),
        db.Index('idx_transacao_user_categoria', 'user_id', 'categoria'),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    tipo = db.Column(db.String(20), nullable=False)  # 'receita' ou 'despesa'
    descricao = db.Column(db.String(200), nullable=False)
    valor = db.Column(db.Float, nullable=False)
    categoria = db.Column(db.String(50), nullable=True)  # Categoria da transação
    data = db.Column(db.Date, default=date.today, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ContaPagar(db.Model):
    __table_args__ = (
        db.Index('idx_conta_user_vencimento', 'user_id', 'data_vencimento'),
        db.Index('idx_conta_user_paga', 'user_id', 'paga'),
        db.Index('idx_conta_user_recorrente', 'user_id', 'recorrente', 'ativo'),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    descricao = db.Column(db.String(200), nullable=False)
    valor = db.Column(db.Float, nullable=False)
    data_vencimento = db.Column(db.Date, nullable=False, index=True)
    paga = db.Column(db.Boolean, default=False, nullable=False, index=True)
    # Campos de recorrência
    recorrente = db.Column(db.Boolean, default=False, nullable=False)
    frequencia = db.Column(db.String(20), nullable=True)  # 'mensal', 'semanal', 'quinzenal', 'bimestral', 'trimestral', 'semestral', 'anual'
    dia_vencimento = db.Column(db.Integer, nullable=True)  # Dia do mês (1-31) para contas recorrentes mensais
    ativo = db.Column(db.Boolean, default=True, nullable=True)  # Se a recorrência está ativa
    data_fim = db.Column(db.Date, nullable=True)  # Data de fim da recorrência (opcional)
    ultima_gerada = db.Column(db.Date, nullable=True)  # Data da última conta gerada
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ValorReceber(db.Model):
    __table_args__ = (
        db.Index('idx_valor_user_recebimento', 'user_id', 'data_recebimento'),
        db.Index('idx_valor_user_recebido', 'user_id', 'recebido'),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    descricao = db.Column(db.String(200), nullable=False)
    valor = db.Column(db.Float, nullable=False)
    data_recebimento = db.Column(db.Date, nullable=False, index=True)
    recebido = db.Column(db.Boolean, default=False, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Recorrente(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    descricao = db.Column(db.String(200), nullable=False)
    valor = db.Column(db.Float, nullable=False)
    dia_vencimento = db.Column(db.Integer, nullable=False)  # Dia do mês (1-31)
    frequencia = db.Column(db.String(20), nullable=False)  # 'mensal', 'semanal', 'quinzenal', 'bimestral', 'trimestral', 'semestral', 'anual'
    ativo = db.Column(db.Boolean, default=True, nullable=False)
    data_inicio = db.Column(db.Date, nullable=False)
    data_fim = db.Column(db.Date, nullable=True)  # Opcional: data de fim da recorrência
    ultima_gerada = db.Column(db.Date, nullable=True)  # Data da última conta gerada
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ------------------------
# FUNÇÕES AUXILIARES
# ------------------------
def require_login(f):
    """Decorator para exigir login"""
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Você precisa fazer login para acessar esta página.", "danger")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    wrapper.__name__ = f.__name__
    return wrapper


def allowed_file(filename):
    """Verifica se o arquivo tem extensão permitida"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']


def validate_image_file(file_path):
    """Valida se o arquivo é realmente uma imagem válida"""
    try:
        # Verificar tipo MIME usando PIL
        with Image.open(file_path) as img:
            img.verify()
        return True
    except Exception:
        return False


def resize_image(file_path, max_size=(800, 800), quality=85):
    """Redimensiona imagem mantendo proporção"""
    try:
        with Image.open(file_path) as img:
            # Converter para RGB se necessário (para JPEG)
            if img.mode in ('RGBA', 'LA', 'P'):
                background = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'P':
                    img = img.convert('RGBA')
                background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
                img = background
            
            # Redimensionar mantendo proporção
            try:
                # Pillow 10.0+
                img.thumbnail(max_size, Image.Resampling.LANCZOS)
            except AttributeError:
                # Versões antigas do Pillow
                img.thumbnail(max_size, Image.LANCZOS)
            
            # Salvar com qualidade otimizada
            img.save(file_path, optimize=True, quality=quality)
        return True
    except Exception as e:
        logger.error(f"Erro ao redimensionar imagem: {e}", exc_info=True)
        return False


def validar_email(email):
    """Valida o formato do email"""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None


def get_page_args(page_parameter='page', per_page_parameter='per_page', per_page_default=20):
    """Obtém argumentos de paginação da requisição"""
    page = request.args.get(page_parameter, type=int, default=1)
    per_page = request.args.get(per_page_parameter, type=int, default=per_page_default)
    if page < 1:
        page = 1
    if per_page < 1:
        per_page = per_page_default
    if per_page > 100:
        per_page = 100
    offset = (page - 1) * per_page
    return page, per_page, offset


class Pagination:
    """Classe de paginação customizada compatível com Flask 3.0"""
    def __init__(self, page, per_page, total, css_framework='bootstrap5', record_name='registros', format_total=True, format_number=True, **kwargs):
        self.page = page
        self.per_page = per_page
        self.total = total
        self.css_framework = css_framework
        self.record_name = record_name
        self.format_total = format_total
        self.format_number = format_number
        self.pages = (total + per_page - 1) // per_page if total > 0 else 1
        if self.page > self.pages:
            self.page = self.pages
    
    @property
    def links(self):
        """Gera links de paginação em HTML"""
        if self.pages <= 1:
            return Markup('')
        
        html = ['<nav aria-label="Paginação">', '<ul class="pagination justify-content-center">']
        
        # Botão Anterior
        if self.page > 1:
            prev_page = self.page - 1
            url = self._build_url(prev_page)
            html.append(f'<li class="page-item"><a class="page-link" href="{url}">Anterior</a></li>')
        else:
            html.append('<li class="page-item disabled"><span class="page-link">Anterior</span></li>')
        
        # Números das páginas
        start_page = max(1, self.page - 2)
        end_page = min(self.pages, self.page + 2)
        
        if start_page > 1:
            url = self._build_url(1)
            html.append(f'<li class="page-item"><a class="page-link" href="{url}">1</a></li>')
            if start_page > 2:
                html.append('<li class="page-item disabled"><span class="page-link">...</span></li>')
        
        for p in range(start_page, end_page + 1):
            if p == self.page:
                html.append(f'<li class="page-item active"><span class="page-link">{p}</span></li>')
            else:
                url = self._build_url(p)
                html.append(f'<li class="page-item"><a class="page-link" href="{url}">{p}</a></li>')
        
        if end_page < self.pages:
            if end_page < self.pages - 1:
                html.append('<li class="page-item disabled"><span class="page-link">...</span></li>')
            url = self._build_url(self.pages)
            html.append(f'<li class="page-item"><a class="page-link" href="{url}">{self.pages}</a></li>')
        
        # Botão Próximo
        if self.page < self.pages:
            next_page = self.page + 1
            url = self._build_url(next_page)
            html.append(f'<li class="page-item"><a class="page-link" href="{url}">Próximo</a></li>')
        else:
            html.append('<li class="page-item disabled"><span class="page-link">Próximo</span></li>')
        
        html.append('</ul>')
        html.append('</nav>')
        
        return Markup(''.join(html))
    
    def _build_url(self, page):
        """Constrói URL com parâmetros de paginação"""
        args = request.args.to_dict()
        args['page'] = page
        # Manter endpoint atual ou usar 'home' como fallback
        endpoint = request.endpoint if hasattr(request, 'endpoint') and request.endpoint else 'home'
        return url_for(endpoint, **args)


def get_user_foto_url(user):
    """Retorna a URL da foto de perfil do usuário"""
    if user.foto_perfil and os.path.exists(os.path.join(app.config['UPLOAD_FOLDER'], user.foto_perfil)):
        return url_for('static', filename=f"uploads/{user.foto_perfil}")
    return url_for('static', filename='images/default-avatar.svg')


def calcular_proxima_data_vencimento(conta, data_referencia=None):
    """Calcula a próxima data de vencimento baseada na frequência e data de referência"""
    if data_referencia is None:
        data_referencia = date.today()
    
    # Se há data_fim e já passou, retorna None
    if conta.data_fim and conta.data_fim < data_referencia:
        return None
    
    # Determinar data base para cálculo
    # Se já geramos uma conta, próxima será após a última gerada
    # Se não, próxima será a data_vencimento original
    if conta.ultima_gerada:
        data_base = conta.ultima_gerada
    else:
        data_base = conta.data_vencimento
    
    # Calcular próxima data baseada na frequência
    if conta.frequencia == 'semanal':
        # Para semanal, avançar 7 dias a partir da data base
        proxima_data = data_base + timedelta(days=7)
        # Avançar até passar da data de referência
        while proxima_data <= data_referencia:
            proxima_data += timedelta(days=7)
            
    elif conta.frequencia == 'quinzenal':
        # Para quinzenal, avançar 15 dias a partir da data base
        proxima_data = data_base + timedelta(days=15)
        # Avançar até passar da data de referência
        while proxima_data <= data_referencia:
            proxima_data += timedelta(days=15)
            
    else:
        # Para frequências baseadas em meses (mensal, bimestral, etc.)
        # Usar o dia_vencimento do mês
        
        # Função auxiliar para calcular data do mês
        def calcular_data_mes(ano, mes, dia):
            """Calcula a data, ajustando para o último dia do mês se necessário"""
            try:
                return date(ano, mes, dia)
            except ValueError:
                # Se o dia não existe no mês (ex: 31 em fevereiro)
                if mes == 12:
                    ultimo_dia = (date(ano + 1, 1, 1) - timedelta(days=1)).day
                else:
                    ultimo_dia = (date(ano, mes + 1, 1) - timedelta(days=1)).day
                return date(ano, mes, min(dia, ultimo_dia))
        
        # Determinar quantos meses avançar
        meses_avancar = {
            'mensal': 1,
            'bimestral': 2,
            'trimestral': 3,
            'semestral': 6,
            'anual': 12
        }.get(conta.frequencia, 1)  # Padrão: mensal
        
        dia = conta.dia_vencimento if conta.dia_vencimento else data_base.day
        
        # Se ainda não geramos nenhuma conta, calcular a partir da data_vencimento
        # Se já geramos, calcular a partir do mês seguinte à última gerada
        if conta.ultima_gerada:
            # Começar do mês seguinte à última gerada
            ano = data_base.year
            mes = data_base.month
            mes += meses_avancar
        else:
            # Começar do mês da data_vencimento, usando o dia_vencimento
            ano = data_base.year
            mes = data_base.month
            # Se o dia_vencimento do mês atual já passou, usar o próximo período
            primeira_data = calcular_data_mes(ano, mes, dia)
            if primeira_data < data_base:
                # Se já passou, avançar para o próximo período
                mes += meses_avancar
        
        # Ajustar mês/ano se necessário
        while mes > 12:
            mes -= 12
            ano += 1
        
        proxima_data = calcular_data_mes(ano, mes, dia)
        
        # Se a data calculada é anterior ou igual à data de referência, avançar mais períodos
        while proxima_data <= data_referencia:
            mes += meses_avancar
            while mes > 12:
                mes -= 12
                ano += 1
            proxima_data = calcular_data_mes(ano, mes, dia)
    
    # Verificar se há data_fim
    if conta.data_fim and proxima_data > conta.data_fim:
        return None
    
    return proxima_data


@app.context_processor
def inject_notifications():
    """Injeta notificações no contexto de todos os templates."""
    if "user_id" not in session:
        return {}

    user_id = session["user_id"]
    hoje = date.today()
    data_limite_notificacao = hoje + timedelta(days=3)

    # Notificações: valores a receber que vencem hoje ou nos próximos 3 dias
    notificacoes_receber = ValorReceber.query.filter_by(
        user_id=user_id, recebido=False
    ).filter(
        ValorReceber.data_recebimento >= hoje,
        ValorReceber.data_recebimento <= data_limite_notificacao
    ).order_by(ValorReceber.data_recebimento.asc()).all()

    # Notificações: contas a pagar que vencem hoje ou nos próximos 3 dias
    notificacoes_pagar = ContaPagar.query.filter_by(
        user_id=user_id, paga=False
    ).filter(
        ContaPagar.data_vencimento >= hoje,
        ContaPagar.data_vencimento <= data_limite_notificacao
    ).order_by(ContaPagar.data_vencimento.asc()).all()

    total_notificacoes = len(notificacoes_receber) + len(notificacoes_pagar)

    return dict(
        notificacoes_pagar_global=notificacoes_pagar,
        notificacoes_receber_global=notificacoes_receber,
        total_notificacoes_global=total_notificacoes
    )


@app.context_processor
def inject_csrf_token():
    """Injeta função csrf_token() nos templates para gerar campo hidden CSRF"""
    from markupsafe import Markup
    from flask import has_request_context
    def csrf_token():
        """Retorna o campo hidden do token CSRF"""
        if not has_request_context():
            return Markup('')
        try:
            from flask_wtf.csrf import generate_csrf
            token_value = generate_csrf()
            # Retorna o campo hidden como Markup (HTML seguro)
            # Usamos format para garantir que o valor seja inserido corretamente
            html = '<input type="hidden" name="csrf_token" value="{}">'.format(token_value)
            return Markup(html)
        except Exception as e:
            # Se houver erro, retorna string vazia
            logger.error(f"Erro ao gerar CSRF token: {e}", exc_info=True)
            return Markup('')
    return dict(csrf_token=csrf_token)

# Função para enviar email

def enviar_email(destinatario, assunto, corpo):
    try:
        msg = Message(assunto, recipients=[destinatario], body=corpo)
        mail.send(msg)
        logger.info(f"Email enviado com sucesso para: {destinatario}")
    except Exception as e:
        logger.error(f"Erro ao enviar email para {destinatario}: {e}", exc_info=True)
        raise

# ------------------------
# ROTAS
# ------------------------

@app.route('/')
@require_login
def home():
    user = User.query.get(session["user_id"])

    # Calcular receitas, despesas e saldo
    receitas = db.session.query(db.func.sum(Transacao.valor)).filter_by(
        user_id=user.id, tipo="receita"
    ).scalar() or 0.0

    despesas = db.session.query(db.func.sum(Transacao.valor)).filter_by(
        user_id=user.id, tipo="despesa"
    ).scalar() or 0.0

    saldo = receitas - despesas

    # Buscar contas a pagar pendentes (não pagas e com data futura ou hoje)
    contas_pagar = ContaPagar.query.filter_by(
        user_id=user.id, paga=False
    ).filter(
        ContaPagar.data_vencimento >= date.today()
    ).order_by(ContaPagar.data_vencimento.asc()).all()

    # Formatar contas a pagar para o template
    contas_pagar_formatadas = [
        (c.id, c.descricao, c.valor, c.data_vencimento.strftime("%d/%m/%Y"))
        for c in contas_pagar
    ]

    # Buscar valores a receber pendentes (não recebidos e com data futura ou hoje)
    valores_receber = ValorReceber.query.filter_by(
        user_id=user.id, recebido=False
    ).filter(
        ValorReceber.data_recebimento >= date.today()
    ).order_by(ValorReceber.data_recebimento.asc()).all()

    # Formatar valores a receber para o template
    valores_receber_formatados = [
        (v.id, v.descricao, v.valor, v.data_recebimento.strftime("%d/%m/%Y"))
        for v in valores_receber
    ]

    # Buscar metas ativas (apenas as que não estão concluídas, limitadas a 5)
    metas_usuario = Meta.query.filter_by(
        user_id=user.id, status='ativa'
    ).order_by(Meta.created_at.desc()).limit(5).all()
    
    # Atualizar status das metas se necessário
    hoje = date.today()
    for meta in metas_usuario:
        if meta.valor_atual >= meta.valor_objetivo and meta.status != 'concluida':
            meta.status = 'concluida'
            try:
                db.session.commit()
            except Exception as e:
                db.session.rollback()
    
    # Buscar novamente após atualização (para não mostrar as que foram marcadas como concluídas)
    metas_usuario = Meta.query.filter_by(
        user_id=user.id, status='ativa'
    ).order_by(Meta.created_at.desc()).limit(5).all()

    # Buscar últimas transações (receitas e despesas)
    ultimas_transacoes = Transacao.query.filter_by(
        user_id=user.id
    ).order_by(
        Transacao.created_at.desc()
    ).limit(10).all()

    # Buscar dados para o gráfico (últimos 6 meses) - Otimizado
    data_limite = date.today() - timedelta(days=180)
    
    # Buscar transações do período (otimizado com índices)
    transacoes_grafico = Transacao.query.filter_by(
        user_id=user.id
    ).filter(
        Transacao.data >= data_limite
    ).all()

    # Agrupar por mês (processamento em memória é rápido para 6 meses)
    receitas_mensais = defaultdict(float)
    despesas_mensais = defaultdict(float)

    for transacao in transacoes_grafico:
        mes_ano = transacao.data.strftime("%Y-%m")
        if transacao.tipo == "receita":
            receitas_mensais[mes_ano] += transacao.valor
        else:
            despesas_mensais[mes_ano] += transacao.valor

    # Ordenar meses e preparar dados para o gráfico
    todos_meses = sorted(set(list(receitas_mensais.keys()) + list(despesas_mensais.keys())))

    # Garantir últimos 6 meses (mesmo que vazios)
    meses_grafico = []
    receitas_data = []
    despesas_data = []
    meses_labels = []

    # Calcular últimos 6 meses corretamente
    hoje = date.today()
    for i in range(5, -1, -1):
        # Calcular mês atual - i meses
        ano = hoje.year
        mes = hoje.month - i

        # Ajustar se o mês for negativo
        while mes <= 0:
            mes += 12
            ano -= 1

        # Criar data do primeiro dia do mês
        mes_str = f"{ano:04d}-{mes:02d}"
        # Garantir que os valores sejam float para a conversão JSON
        receitas_data.append(float(receitas_mensais.get(mes_str, 0)))
        despesas_data.append(float(despesas_mensais.get(mes_str, 0)))

        # Formatar label do mês
        try:
            data_mes = datetime(ano, mes, 1)
            # Usar nomes em português
            meses_pt = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 
                       'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']
            meses_labels.append(f"{meses_pt[mes-1]}/{ano}")
        except:
            meses_labels.append(mes_str)

    return render_template(
        "index.html",
        user=user,
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        receitas=receitas,
        despesas=despesas,
        saldo=saldo,
        contas_pagar=contas_pagar_formatadas,
        total_contas_pagar=len(contas_pagar_formatadas),
        valores_receber=valores_receber_formatados,
        total_valores_receber=len(valores_receber_formatados),
        data_hoje=date.today(),
        ultimas_transacoes=ultimas_transacoes,
        meses_grafico=meses_labels,
        receitas_grafico=receitas_data,
        despesas_grafico=despesas_data,
        metas=metas_usuario
    )


@app.route('/login', methods=["GET", "POST"])
@limiter.limit("5 per minute")
def login():
    if "user_id" in session:
        return redirect(url_for("home"))
    
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        senha = request.form.get("senha", "")
        
        if not email or not senha:
            flash("Por favor, preencha todos os campos.", "danger")
            return redirect(url_for("login"))

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(senha):
            session["user_id"] = user.id
            logger.info(f"Login bem-sucedido: {email} (ID: {user.id})")
            flash("Login efetuado com sucesso!", "success")
            return redirect(url_for("home"))
        else:
            logger.warning(f"Tentativa de login falhou: {email}")
            flash("Email ou senha inválidos", "danger")
            return redirect(url_for("login"))

    return render_template("login.html")


@app.route('/register', methods=["GET", "POST"])
@limiter.limit("3 per minute")
def register():
    if "user_id" in session:
        return redirect(url_for("home"))
    
    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip()
        senha = request.form.get("senha", "")
        
        # Validações
        if not nome or not email or not senha:
            flash("Por favor, preencha todos os campos.", "danger")
            return redirect(url_for("register"))
        
        if len(senha) < 6:
            flash("A senha deve ter pelo menos 6 caracteres.", "danger")
            return redirect(url_for("register"))
        
        # Valida formato do email
        if not validar_email(email):
            flash("Por favor, insira um email válido.", "danger")
            return redirect(url_for("register"))
        
        # Verifica se o email já existe
        if User.query.filter_by(email=email).first():
            flash("Email já cadastrado!", "warning")
            return redirect(url_for("register"))

        novo_usuario = User(nome=nome, email=email)
        novo_usuario.set_password(senha)

        try:
            db.session.add(novo_usuario)
            db.session.commit()
            logger.info(f"Novo usuário registrado: {email} (ID: {novo_usuario.id})")
            flash("Conta criada com sucesso! Faça login.", "success")
            return redirect(url_for("login"))
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao registrar usuário {email}: {e}", exc_info=True)
            flash("Erro ao criar conta. Tente novamente.", "danger")
            return redirect(url_for("register"))

    return render_template("register.html")


@app.route('/logout')
@require_login
def logout():
    user_id = session.get("user_id")
    session.pop("user_id", None)
    logger.info(f"Usuário {user_id} fez logout")
    flash("Você saiu da conta.", "info")
    return redirect(url_for("login"))


# ------------------------
# RECUPERAR SENHA
# ------------------------
@app.route('/recuperar_senha', methods=["GET", "POST"])
@limiter.limit("3 per minute")
def recuperar_senha():
    email = None
    if "user_id" in session:
        user = User.query.get(session["user_id"])
        email = user.email
    if request.method == "POST":
        if email:
            # Usuário logado, pega email da sessão
            pass
        else:
            email = request.form.get("email", "").strip()
        if not email:
            flash("Informe o email.", "danger")
            return redirect(url_for("recuperar_senha"))
        user = User.query.filter_by(email=email).first()
        if not user:
            flash("Email não encontrado.", "danger")
            return redirect(url_for("recuperar_senha"))
        # Gerar token
        token = serializer.dumps(email, salt="recuperar-senha")
        link = url_for("resetar_senha", token=token, _external=True)
        assunto = "Recuperação de senha - Dim Finance"
        corpo = f"Olá,\n\nPara redefinir sua senha, clique no link abaixo:\n{link}\n\nSe você não solicitou, ignore este email.\n\nEquipe Dim Finance"
        try:
            enviar_email(email, assunto, corpo)
            logger.info(f"Email de recuperação de senha enviado para: {email}")
            flash("Email de recuperação enviado! Verifique sua caixa de entrada.", "success")
        except Exception as e:
            logger.error(f"Erro ao enviar email de recuperação para {email}: {e}", exc_info=True)
            flash("Erro ao enviar email. Tente novamente mais tarde.", "danger")
        return redirect(url_for("login"))
    return render_template("recuperar_senha.html")


@app.route('/resetar_senha/<token>', methods=["GET", "POST"])
def resetar_senha(token):
    try:
        email = serializer.loads(token, salt="recuperar-senha", max_age=3600)
    except SignatureExpired:
        flash("O link expirou. Solicite novamente.", "danger")
        return redirect(url_for("recuperar_senha"))
    except BadSignature:
        flash("Link inválido.", "danger")
        return redirect(url_for("recuperar_senha"))
    user = User.query.filter_by(email=email).first()
    if not user:
        flash("Usuário não encontrado.", "danger")
        return redirect(url_for("recuperar_senha"))
    if request.method == "POST":
        senha = request.form.get("senha", "")
        if not senha or len(senha) < 6:
            flash("Senha inválida.", "danger")
            return redirect(url_for("resetar_senha", token=token))
        user.set_password(senha)
        db.session.commit()
        logger.info(f"Senha redefinida com sucesso para: {email}")
        flash("Senha redefinida com sucesso!", "success")
        return redirect(url_for("login"))
    return render_template("resetar_senha.html", token=token)

# Categorias padrão
CATEGORIAS_RECEITAS = [
    "Salário", "Freelance", "Investimentos", "Vendas", "Outros"
]

CATEGORIAS_DESPESAS = [
    "Alimentação", "Transporte", "Moradia", "Saúde", "Educação", 
    "Lazer", "Compras", "Contas", "Impostos", "Metas", "Outros"
]

@app.route('/add_transacao', methods=["POST"])
@require_login
def add_transacao():
    user = User.query.get(session["user_id"])
    
    tipo = request.form.get("tipo", "").strip()
    descricao = request.form.get("descricao", "").strip()
    valor_str = request.form.get("valor", "").strip()
    categoria = request.form.get("categoria", "").strip()
    
    # Validações
    if not tipo or tipo not in ["receita", "despesa"]:
        flash("Tipo de transação inválido.", "danger")
        return redirect(url_for("home"))
    
    if not descricao:
        flash("Descrição é obrigatória.", "danger")
        return redirect(url_for("home"))
    
    try:
        valor = float(valor_str)
        if valor <= 0:
            flash("O valor deve ser maior que zero.", "danger")
            return redirect(url_for("home"))
    except (ValueError, TypeError):
        flash("Valor inválido.", "danger")
        return redirect(url_for("home"))
    
    # Validar categoria
    if tipo == "receita":
        categorias_validas = CATEGORIAS_RECEITAS
    else:
        categorias_validas = CATEGORIAS_DESPESAS
    
    if categoria and categoria not in categorias_validas:
        categoria = None  # Usar None se categoria inválida
    
    # Criar transação
    nova_transacao = Transacao(
        user_id=user.id,
        tipo=tipo,
        descricao=descricao,
        valor=valor,
        categoria=categoria if categoria else None,
        data=date.today()
    )
    
    try:
        db.session.add(nova_transacao)
        db.session.commit()
        logger.info(f"Transação criada: {tipo} - R$ {valor:.2f} - Usuário {user.id}")
        flash(f"{tipo.capitalize()} adicionada com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao criar transação para usuário {user.id}: {e}", exc_info=True)
        flash("Erro ao adicionar transação. Tente novamente.", "danger")
    
    return redirect(url_for("home"))


@app.route('/add_conta_pagar', methods=["POST"])
@require_login
def add_conta_pagar():
    user = User.query.get(session["user_id"])
    
    descricao = request.form.get("descricao", "").strip()
    valor_str = request.form.get("valor", "").strip()
    data_vencimento_str = request.form.get("data_vencimento", "").strip()
    
    # Campos de recorrência
    is_recorrente = request.form.get("recorrente") == "on"
    frequencia = request.form.get("frequencia", "").strip() or None
    dia_vencimento_str = request.form.get("dia_vencimento", "").strip() or None
    data_fim_str = request.form.get("data_fim", "").strip() or None
    ativo = request.form.get("ativo") == "on" if is_recorrente else False
    
    # Verificar de onde veio a requisição
    next_page = request.form.get('next', None) or request.referrer
    redirect_to = url_for("home")
    
    if next_page and 'contas_pagar' in next_page:
        redirect_to = url_for("contas_pagar")
    
    # Validações
    if not descricao:
        flash("Descrição é obrigatória.", "danger")
        return redirect(redirect_to)
    
    try:
        valor = float(valor_str)
        if valor <= 0:
            flash("O valor deve ser maior que zero.", "danger")
            return redirect(redirect_to)
    except (ValueError, TypeError):
        flash("Valor inválido.", "danger")
        return redirect(redirect_to)
    
    try:
        data_vencimento = datetime.strptime(data_vencimento_str, "%Y-%m-%d").date()
        # Validar se a data de vencimento não é no passado (opcional, mas recomendado)
        # Comentado para permitir cadastro de contas vencidas
        # if data_vencimento < date.today():
        #     flash("A data de vencimento não pode ser no passado.", "danger")
        #     return redirect(redirect_to)
    except (ValueError, TypeError):
        flash("Data inválida.", "danger")
        return redirect(redirect_to)
    
    # Validações de recorrência
    dia_vencimento = None
    data_fim = None
    
    if is_recorrente:
        if not frequencia:
            flash("Frequência é obrigatória para contas recorrentes.", "danger")
            return redirect(redirect_to)
        
        frequencias_validas = ['mensal', 'semanal', 'quinzenal', 'bimestral', 'trimestral', 'semestral', 'anual']
        if frequencia not in frequencias_validas:
            flash("Frequência inválida.", "danger")
            return redirect(redirect_to)
        
        # Para frequências mensais, bimestrais, etc., usar dia_vencimento
        if frequencia in ['mensal', 'bimestral', 'trimestral', 'semestral', 'anual']:
            if dia_vencimento_str:
                try:
                    dia_vencimento = int(dia_vencimento_str)
                    if dia_vencimento < 1 or dia_vencimento > 31:
                        flash("Dia de vencimento deve estar entre 1 e 31.", "danger")
                        return redirect(redirect_to)
                except (ValueError, TypeError):
                    flash("Dia de vencimento inválido.", "danger")
                    return redirect(redirect_to)
            else:
                # Se não informado, usar o dia da data de vencimento
                dia_vencimento = data_vencimento.day
        
        if data_fim_str:
            try:
                data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
                if data_fim < data_vencimento:
                    flash("Data de fim deve ser posterior à data de vencimento.", "danger")
                    return redirect(redirect_to)
            except (ValueError, TypeError):
                flash("Data de fim inválida.", "danger")
                return redirect(redirect_to)
    
    # Criar conta a pagar
    nova_conta = ContaPagar(
        user_id=user.id,
        descricao=descricao,
        valor=valor,
        data_vencimento=data_vencimento,
        paga=False,
        recorrente=is_recorrente,
        frequencia=frequencia,
        dia_vencimento=dia_vencimento,
        ativo=ativo if is_recorrente else None,
        data_fim=data_fim,
        ultima_gerada=None
    )
    
    try:
        db.session.add(nova_conta)
        db.session.commit()
        if is_recorrente:
            logger.info(f"Conta recorrente criada: {descricao} - R$ {valor:.2f} - Usuário {user.id}")
            flash("Conta recorrente adicionada com sucesso!", "success")
        else:
            logger.info(f"Conta a pagar criada: {descricao} - R$ {valor:.2f} - Usuário {user.id}")
            flash("Conta a pagar adicionada com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao criar conta a pagar para usuário {user.id}: {e}", exc_info=True)
        flash("Erro ao adicionar conta a pagar. Tente novamente.", "danger")
    
    return redirect(redirect_to)


@app.route('/pagar_conta/<int:conta_id>', methods=["POST"])
@require_login
def pagar_conta(conta_id):
    user = User.query.get(session["user_id"])
    
    conta = ContaPagar.query.get_or_404(conta_id)
    
    # Verificar se a conta pertence ao usuário
    if conta.user_id != user.id:
        flash("Você não tem permissão para pagar esta conta.", "danger")
        return redirect(url_for("home"))
    
    # Verificar de onde veio a requisição
    next_page = request.form.get('next', None) or request.referrer
    redirect_to = url_for("home")
    
    if next_page and 'contas_pagar' in next_page:
        redirect_to = url_for("contas_pagar")
    
    # Marcar como paga e criar uma transação de despesa
    if not conta.paga:
        conta.paga = True
        # Criar transação de despesa
        transacao = Transacao(
            user_id=user.id,
            tipo="despesa",
            descricao=f"Conta a pagar: {conta.descricao}",
            valor=conta.valor,
            data=date.today()
        )
        db.session.add(transacao)
        # --- NOVA LOGICA: Se for recorrente ativa, gerar próxima ocorrência imediatamente ---
        if conta.recorrente and conta.ativo:
            from datetime import timedelta
            # calcular a próxima data após esta ocorrência
            proxima_data = calcular_proxima_data_vencimento(conta, conta.data_vencimento)
            if proxima_data:
                # Verifica se já existe próxima pendente
                existe_futura = ContaPagar.query.filter_by(
                    user_id=user.id,
                    descricao=conta.descricao,
                    recorrente=True,
                    paga=False,
                    data_vencimento=proxima_data
                ).first()
                if not existe_futura:
                    nova_conta = ContaPagar(
                        user_id=user.id,
                        descricao=conta.descricao,
                        valor=conta.valor,
                        data_vencimento=proxima_data,
                        paga=False,
                        recorrente=True,
                        frequencia=conta.frequencia,
                        dia_vencimento=conta.dia_vencimento,
                        ativo=conta.ativo,
                        data_fim=conta.data_fim,
                        ultima_gerada=None # só será setada depois do pagamento.
                    )
                    # Atualiza ultima_gerada da recorrente original
                    conta.ultima_gerada = proxima_data
                    db.session.add(nova_conta)
        try:
            db.session.commit()
            logger.info(f"Conta paga: {conta.descricao} - R$ {conta.valor:.2f} - Usuário {user.id}")
            flash("Conta paga com sucesso!", "success")
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao pagar conta para usuário {user.id}: {e}", exc_info=True)
            flash("Erro ao pagar conta. Tente novamente.", "danger")
    else:
        flash("Esta conta já foi paga.", "warning")
    
    return redirect(redirect_to)


@app.route('/add_valor_receber', methods=["POST"])
@require_login
def add_valor_receber():
    user = User.query.get(session["user_id"])
    
    descricao = request.form.get("descricao", "").strip()
    valor_str = request.form.get("valor", "").strip()
    data_recebimento_str = request.form.get("data_recebimento", "").strip()
    
    # Verificar de onde veio a requisição
    next_page = request.form.get('next', None) or request.referrer
    redirect_to = url_for("home")
    
    if next_page and 'valores_receber' in next_page:
        redirect_to = url_for("valores_receber")
    
    # Validações
    if not descricao:
        flash("Descrição é obrigatória.", "danger")
        return redirect(redirect_to)
    
    try:
        valor = float(valor_str)
        if valor <= 0:
            flash("O valor deve ser maior que zero.", "danger")
            return redirect(redirect_to)
    except (ValueError, TypeError):
        flash("Valor inválido.", "danger")
        return redirect(redirect_to)
    
    try:
        data_recebimento = datetime.strptime(data_recebimento_str, "%Y-%m-%d").date()
        if data_recebimento < date.today():
            flash("A data de recebimento não pode ser no passado.", "danger")
            return redirect(redirect_to)
    except (ValueError, TypeError):
        flash("Data inválida.", "danger")
        return redirect(redirect_to)
    
    # Criar valor a receber
    novo_valor = ValorReceber(
        user_id=user.id,
        descricao=descricao,
        valor=valor,
        data_recebimento=data_recebimento,
        recebido=False
    )
    
    try:
        db.session.add(novo_valor)
        db.session.commit()
        logger.info(f"Valor a receber criado: {descricao} - R$ {valor:.2f} - Usuário {user.id}")
        flash("Valor a receber adicionado com sucesso!", "success")
    except Exception as e:
        logger.error(f"Erro ao criar valor a receber para usuário {user.id}: {e}", exc_info=True)
        db.session.rollback()
        flash("Erro ao adicionar valor a receber. Tente novamente.", "danger")
    
    return redirect(redirect_to)


@app.route('/receber_valor/<int:valor_id>', methods=["POST"])
@require_login
def receber_valor(valor_id):
    user = User.query.get(session["user_id"])
    
    valor_receber = ValorReceber.query.get_or_404(valor_id)
    
    # Verificar se o valor pertence ao usuário
    if valor_receber.user_id != user.id:
        flash("Você não tem permissão para receber este valor.", "danger")
        return redirect(url_for("home"))
    
    # Verificar de onde veio a requisição
    next_page = request.form.get('next', None) or request.referrer
    redirect_to = url_for("home")
    
    if next_page and 'valores_receber' in next_page:
        redirect_to = url_for("valores_receber")
    
    # Marcar como recebido e criar uma transação de receita
    if not valor_receber.recebido:
        valor_receber.recebido = True
        
        # Criar transação de receita
        transacao = Transacao(
            user_id=user.id,
            tipo="receita",
            descricao=f"Valor a receber: {valor_receber.descricao}",
            valor=valor_receber.valor,
            data=date.today()
        )
        
        try:
            db.session.add(transacao)
            db.session.commit()
            logger.info(f"Valor recebido: {valor_receber.descricao} - R$ {valor_receber.valor:.2f} - Usuário {user.id}")
            flash("Valor recebido com sucesso!", "success")
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao receber valor para usuário {user.id}: {e}", exc_info=True)
            flash("Erro ao receber valor. Tente novamente.", "danger")
    else:
        flash("Este valor já foi recebido.", "warning")
    
    return redirect(redirect_to)


@app.route('/editar_conta_pagar/<int:conta_id>', methods=["GET", "POST"])
@require_login
def editar_conta_pagar(conta_id):
    """Edita uma conta a pagar"""
    user = User.query.get(session["user_id"])
    conta = ContaPagar.query.get_or_404(conta_id)
    
    # Verificar se a conta pertence ao usuário
    if conta.user_id != user.id:
        flash("Você não tem permissão para editar esta conta.", "danger")
        return redirect(url_for("contas_pagar"))
    
    if request.method == "POST":
        descricao = request.form.get("descricao", "").strip()
        valor_str = request.form.get("valor", "").strip()
        data_vencimento_str = request.form.get("data_vencimento", "").strip()
        
        # Campos de recorrência
        is_recorrente = request.form.get("recorrente") == "on"
        frequencia = request.form.get("frequencia", "").strip() or None
        dia_vencimento_str = request.form.get("dia_vencimento", "").strip() or None
        data_fim_str = request.form.get("data_fim", "").strip() or None
        ativo = request.form.get("ativo") == "on" if is_recorrente else False
        
        # Validações
        if not descricao:
            flash("Descrição é obrigatória.", "danger")
            return redirect(url_for("editar_conta_pagar", conta_id=conta_id))
        
        try:
            valor = float(valor_str)
            if valor <= 0:
                flash("O valor deve ser maior que zero.", "danger")
                return redirect(url_for("editar_conta_pagar", conta_id=conta_id))
        except (ValueError, TypeError):
            flash("Valor inválido.", "danger")
            return redirect(url_for("editar_conta_pagar", conta_id=conta_id))
        
        try:
            data_vencimento = datetime.strptime(data_vencimento_str, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            flash("Data inválida.", "danger")
            return redirect(url_for("editar_conta_pagar", conta_id=conta_id))
        
        # Validações de recorrência
        dia_vencimento = None
        data_fim = None
        
        if is_recorrente:
            if not frequencia:
                flash("Frequência é obrigatória para contas recorrentes.", "danger")
                return redirect(url_for("editar_conta_pagar", conta_id=conta_id))
            
            frequencias_validas = ['mensal', 'semanal', 'quinzenal', 'bimestral', 'trimestral', 'semestral', 'anual']
            if frequencia not in frequencias_validas:
                flash("Frequência inválida.", "danger")
                return redirect(url_for("editar_conta_pagar", conta_id=conta_id))
            
            # Para frequências mensais, bimestrais, etc., usar dia_vencimento
            if frequencia in ['mensal', 'bimestral', 'trimestral', 'semestral', 'anual']:
                if dia_vencimento_str:
                    try:
                        dia_vencimento = int(dia_vencimento_str)
                        if dia_vencimento < 1 or dia_vencimento > 31:
                            flash("Dia de vencimento deve estar entre 1 e 31.", "danger")
                            return redirect(url_for("editar_conta_pagar", conta_id=conta_id))
                    except (ValueError, TypeError):
                        flash("Dia de vencimento inválido.", "danger")
                        return redirect(url_for("editar_conta_pagar", conta_id=conta_id))
                else:
                    # Se não informado, usar o dia da data de vencimento
                    dia_vencimento = data_vencimento.day
            
            if data_fim_str:
                try:
                    data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
                    if data_fim < data_vencimento:
                        flash("Data de fim deve ser posterior à data de vencimento.", "danger")
                        return redirect(url_for("editar_conta_pagar", conta_id=conta_id))
                except (ValueError, TypeError):
                    flash("Data de fim inválida.", "danger")
                    return redirect(url_for("editar_conta_pagar", conta_id=conta_id))
        
        # Atualizar conta
        conta.descricao = descricao
        conta.valor = valor
        conta.data_vencimento = data_vencimento
        conta.recorrente = is_recorrente
        conta.frequencia = frequencia
        conta.dia_vencimento = dia_vencimento
        conta.ativo = ativo if is_recorrente else None
        conta.data_fim = data_fim
        # Não alterar ultima_gerada ao editar
        
        try:
            db.session.commit()
            flash("Conta a pagar atualizada com sucesso!", "success")
            return redirect(url_for("contas_pagar"))
        except Exception as e:
            db.session.rollback()
            flash("Erro ao atualizar conta. Tente novamente.", "danger")
    
    # Preparar frequências para o template
    frequencias_validas = ['mensal', 'semanal', 'quinzenal', 'bimestral', 'trimestral', 'semestral', 'anual']
    
    return render_template(
        "editar_conta_pagar.html",
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        conta=conta,
        data_hoje=date.today(),
        frequencias=frequencias_validas
    )


@app.route('/toggle_conta_recorrente/<int:conta_id>', methods=["POST"])
@require_login
def toggle_conta_recorrente(conta_id):
    """Ativa/desativa uma conta recorrente"""
    user = User.query.get(session["user_id"])
    conta = ContaPagar.query.get_or_404(conta_id)
    
    # Verificar se a conta pertence ao usuário
    if conta.user_id != user.id:
        flash("Você não tem permissão para alterar esta conta.", "danger")
        return redirect(url_for("contas_pagar"))
    
    # Verificar se é recorrente
    if not conta.recorrente:
        flash("Esta conta não é recorrente.", "warning")
        return redirect(url_for("contas_pagar"))
    
    # Alternar status ativo
    conta.ativo = not conta.ativo
    
    try:
        db.session.commit()
        status = "ativada" if conta.ativo else "desativada"
        flash(f"Conta recorrente {status} com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao alterar status da conta recorrente. Tente novamente.", "danger")
    
    return redirect(url_for("contas_pagar"))


@app.route('/excluir_conta_pagar/<int:conta_id>', methods=["POST"])
@require_login
def excluir_conta_pagar(conta_id):
    """Exclui uma conta a pagar"""
    user = User.query.get(session["user_id"])
    conta = ContaPagar.query.get_or_404(conta_id)
    
    # Verificar se a conta pertence ao usuário
    if conta.user_id != user.id:
        flash("Você não tem permissão para excluir esta conta.", "danger")
        return redirect(url_for("contas_pagar"))
    
    try:
        db.session.delete(conta)
        db.session.commit()
        flash("Conta a pagar excluída com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao excluir conta. Tente novamente.", "danger")
    
    return redirect(url_for("contas_pagar"))


@app.route('/editar_valor_receber/<int:valor_id>', methods=["GET", "POST"])
@require_login
def editar_valor_receber(valor_id):
    """Edita um valor a receber"""
    user = User.query.get(session["user_id"])
    valor_receber = ValorReceber.query.get_or_404(valor_id)
    
    # Verificar se o valor pertence ao usuário
    if valor_receber.user_id != user.id:
        flash("Você não tem permissão para editar este valor.", "danger")
        return redirect(url_for("valores_receber"))
    
    if request.method == "POST":
        descricao = request.form.get("descricao", "").strip()
        valor_str = request.form.get("valor", "").strip()
        data_recebimento_str = request.form.get("data_recebimento", "").strip()
        
        # Validações
        if not descricao:
            flash("Descrição é obrigatória.", "danger")
            return redirect(url_for("editar_valor_receber", valor_id=valor_id))
        
        try:
            valor = float(valor_str)
            if valor <= 0:
                flash("O valor deve ser maior que zero.", "danger")
                return redirect(url_for("editar_valor_receber", valor_id=valor_id))
        except (ValueError, TypeError):
            flash("Valor inválido.", "danger")
            return redirect(url_for("editar_valor_receber", valor_id=valor_id))
        
        try:
            data_recebimento = datetime.strptime(data_recebimento_str, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            flash("Data inválida.", "danger")
            return redirect(url_for("editar_valor_receber", valor_id=valor_id))
        
        # Atualizar valor
        valor_receber.descricao = descricao
        valor_receber.valor = valor
        valor_receber.data_recebimento = data_recebimento
        
        try:
            db.session.commit()
            flash("Valor a receber atualizado com sucesso!", "success")
            return redirect(url_for("valores_receber"))
        except Exception as e:
            db.session.rollback()
            flash("Erro ao atualizar valor. Tente novamente.", "danger")
    
    return render_template(
        "editar_valor_receber.html",
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        valor_receber=valor_receber,
        data_hoje=date.today()
    )


@app.route('/excluir_valor_receber/<int:valor_id>', methods=["POST"])
@require_login
def excluir_valor_receber(valor_id):
    """Exclui um valor a receber"""
    user = User.query.get(session["user_id"])
    valor_receber = ValorReceber.query.get_or_404(valor_id)
    
    # Verificar se o valor pertence ao usuário
    if valor_receber.user_id != user.id:
        flash("Você não tem permissão para excluir este valor.", "danger")
        return redirect(url_for("valores_receber"))
    
    try:
        db.session.delete(valor_receber)
        db.session.commit()
        flash("Valor a receber excluído com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao excluir valor. Tente novamente.", "danger")
    
    return redirect(url_for("valores_receber"))


@app.route('/contas_pagar')
@require_login
def contas_pagar():
    """Lista todas as contas a pagar"""
    user = User.query.get(session["user_id"])
    
    # Gerar contas automaticamente para contas recorrentes ativas
    hoje = date.today()
    contas_geradas = 0
    
    # Buscar todas as contas recorrentes ativas do usuário
    contas_recorrentes = ContaPagar.query.filter_by(
        user_id=user.id,
        recorrente=True,
        ativo=True
    ).all()
    
    for conta_rec in contas_recorrentes:
        # Gerar todas as contas que estão vencidas ou venceram
        while True:
            # Calcular próxima data de vencimento
            proxima_data = calcular_proxima_data_vencimento(conta_rec, hoje)
            
            if not proxima_data:
                break  # Não há mais datas para gerar (data_fim passou)
            
            # Se a próxima data é futura, não precisa gerar mais
            if proxima_data > hoje:
                break
            
            # Verificar se já existe uma conta a pagar com esta descrição e data
            conta_existente = ContaPagar.query.filter_by(
                user_id=user.id,
                descricao=conta_rec.descricao,
                data_vencimento=proxima_data,
                paga=False
            ).first()
            
            # Se já existe, não gerar novamente
            if conta_existente:
                # Atualizar última data gerada mesmo assim
                if not conta_rec.ultima_gerada or conta_rec.ultima_gerada < proxima_data:
                    conta_rec.ultima_gerada = proxima_data
                    try:
                        db.session.commit()
                    except:
                        db.session.rollback()
                break
            
            # Criar nova conta a pagar (não recorrente, é uma instância gerada)
            nova_conta = ContaPagar(
                user_id=user.id,
                descricao=conta_rec.descricao,
                valor=conta_rec.valor,
                data_vencimento=proxima_data,
                paga=False,
                recorrente=False  # A conta gerada não é recorrente
            )
            
            # Atualizar última data gerada
            conta_rec.ultima_gerada = proxima_data
            
            try:
                db.session.add(nova_conta)
                db.session.commit()
                contas_geradas += 1
            except Exception as e:
                db.session.rollback()
                break  # Se houver erro, parar de tentar gerar para esta recorrente
    
    # Se foram geradas contas, mostrar mensagem
    if contas_geradas > 0:
        flash(f"{contas_geradas} conta(s) recorrente(s) gerada(s) automaticamente!", "success")
    
    # Buscar parâmetros de filtro
    data_inicio_str = request.args.get("data_inicio", "")
    data_fim_str = request.args.get("data_fim", "")
    status = request.args.get("status", "pendentes")  # pendentes, pagas, todas
    tipo_filtro = request.args.get("tipo", "todas")  # todas, recorrentes, nao_recorrentes
    
    # Query base
    query = ContaPagar.query.filter_by(user_id=user.id)
    
    # Aplicar filtro de tipo (recorrente ou não)
    if tipo_filtro == "recorrentes":
        query = query.filter_by(recorrente=True)
    elif tipo_filtro == "nao_recorrentes":
        query = query.filter_by(recorrente=False)
    # Se tipo_filtro == "todas", não aplica filtro
    
    # Aplicar filtro de status
    if status == "pendentes":
        query = query.filter_by(paga=False)
    elif status == "pagas":
        query = query.filter_by(paga=True)
    # Se status == "todas", não aplica filtro
    
    # Aplicar filtros de data se fornecidos
    if data_inicio_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
            query = query.filter(ContaPagar.data_vencimento >= data_inicio)
        except ValueError:
            flash("Data de início inválida.", "danger")
    
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            query = query.filter(ContaPagar.data_vencimento <= data_fim)
        except ValueError:
            flash("Data de fim inválida.", "danger")
    
    # Paginação
    page, per_page, offset = get_page_args(page_parameter='page', per_page_parameter='per_page')
    per_page = min(per_page or 20, 100)  # Máximo 100 por página
    
    # Total de registros (antes da paginação)
    total = query.count()
    
    # Ordenar por data de vencimento e aplicar paginação
    contas = query.order_by(ContaPagar.data_vencimento.asc()).offset(offset).limit(per_page).all()
    
    # Calcular totais (de todas as contas, não apenas da página)
    todas_contas = ContaPagar.query.filter_by(user_id=user.id)
    if tipo_filtro == "recorrentes":
        todas_contas = todas_contas.filter_by(recorrente=True)
    elif tipo_filtro == "nao_recorrentes":
        todas_contas = todas_contas.filter_by(recorrente=False)
    if status == "pendentes":
        todas_contas = todas_contas.filter_by(paga=False)
    elif status == "pagas":
        todas_contas = todas_contas.filter_by(paga=True)
    if data_inicio_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
            todas_contas = todas_contas.filter(ContaPagar.data_vencimento >= data_inicio)
        except ValueError:
            pass
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            todas_contas = todas_contas.filter(ContaPagar.data_vencimento <= data_fim)
        except ValueError:
            pass
    
    todas_contas_list = todas_contas.all()
    total_pendentes = sum(c.valor for c in todas_contas_list if not c.paga)
    total_pagas = sum(c.valor for c in todas_contas_list if c.paga)
    
    # Paginação
    pagination = Pagination(
        page=page,
        per_page=per_page,
        total=total,
        css_framework='bootstrap5',
        record_name='contas',
        format_total=True,
        format_number=True
    )
    
    return render_template(
        "contas_pagar.html",
        user=user,
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        contas=contas,
        pagination=pagination,
        total_pendentes=total_pendentes,
        total_pagas=total_pagas,
        status_selecionado=status,
        tipo_selecionado=tipo_filtro,
        data_inicio=data_inicio_str,
        data_fim=data_fim_str,
        data_hoje=hoje
    )


@app.route('/valores_receber')
@require_login
def valores_receber():
    """Lista todos os valores a receber"""
    user = User.query.get(session["user_id"])
    
    # Buscar parâmetros de filtro
    data_inicio_str = request.args.get("data_inicio", "")
    data_fim_str = request.args.get("data_fim", "")
    status = request.args.get("status", "pendentes")  # pendentes, recebidos, todos
    
    # Query base
    query = ValorReceber.query.filter_by(user_id=user.id)
    
    # Aplicar filtro de status
    if status == "pendentes":
        query = query.filter_by(recebido=False)
    elif status == "recebidos":
        query = query.filter_by(recebido=True)
    # Se status == "todos", não aplica filtro
    
    # Aplicar filtros de data se fornecidos
    if data_inicio_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
            query = query.filter(ValorReceber.data_recebimento >= data_inicio)
        except ValueError:
            flash("Data de início inválida.", "danger")
    
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            query = query.filter(ValorReceber.data_recebimento <= data_fim)
        except ValueError:
            flash("Data de fim inválida.", "danger")
    
    # Paginação
    page, per_page, offset = get_page_args(page_parameter='page', per_page_parameter='per_page')
    per_page = min(per_page or 20, 100)  # Máximo 100 por página
    
    # Total de registros (antes da paginação)
    total = query.count()
    
    # Ordenar por data de recebimento e aplicar paginação
    valores = query.order_by(ValorReceber.data_recebimento.asc()).offset(offset).limit(per_page).all()
    
    # Calcular totais (de todos os valores, não apenas da página)
    todos_valores_query = ValorReceber.query.filter_by(user_id=user.id)
    if status == "pendentes":
        todos_valores_query = todos_valores_query.filter_by(recebido=False)
    elif status == "recebidos":
        todos_valores_query = todos_valores_query.filter_by(recebido=True)
    if data_inicio_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
            todos_valores_query = todos_valores_query.filter(ValorReceber.data_recebimento >= data_inicio)
        except ValueError:
            pass
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            todos_valores_query = todos_valores_query.filter(ValorReceber.data_recebimento <= data_fim)
        except ValueError:
            pass
    
    todos_valores = todos_valores_query.all()
    total_pendentes = sum(v.valor for v in todos_valores if not v.recebido)
    total_recebidos = sum(v.valor for v in todos_valores if v.recebido)
    
    # Paginação
    pagination = Pagination(
        page=page,
        per_page=per_page,
        total=total,
        css_framework='bootstrap5',
        record_name='valores',
        format_total=True,
        format_number=True
    )
    
    return render_template(
        "valores_receber.html",
        user=user,
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        valores=valores,
        pagination=pagination,
        total_pendentes=total_pendentes,
        total_recebidos=total_recebidos,
        status_selecionado=status,
        data_inicio=data_inicio_str,
        data_fim=data_fim_str,
        data_hoje=date.today()
    )


@app.route('/editar_transacao/<int:transacao_id>', methods=["GET", "POST"])
@require_login
def editar_transacao(transacao_id):
    user = User.query.get(session["user_id"])
    transacao = Transacao.query.get_or_404(transacao_id)
    
    # Verificar se a transação pertence ao usuário
    if transacao.user_id != user.id:
        flash("Você não tem permissão para editar esta transação.", "danger")
        return redirect(url_for("home"))
    
    if request.method == "POST":
        descricao = request.form.get("descricao", "").strip()
        valor_str = request.form.get("valor", "").strip()
        categoria = request.form.get("categoria", "").strip()
        data_str = request.form.get("data", "").strip()
        
        # Validações
        if not descricao:
            flash("Descrição é obrigatória.", "danger")
            return redirect(url_for("editar_transacao", transacao_id=transacao_id))
        
        try:
            valor = float(valor_str)
            if valor <= 0:
                flash("O valor deve ser maior que zero.", "danger")
                return redirect(url_for("editar_transacao", transacao_id=transacao_id))
        except (ValueError, TypeError):
            flash("Valor inválido.", "danger")
            return redirect(url_for("editar_transacao", transacao_id=transacao_id))
        
        # Validar categoria
        if transacao.tipo == "receita":
            categorias_validas = CATEGORIAS_RECEITAS
        else:
            categorias_validas = CATEGORIAS_DESPESAS
        
        if categoria and categoria not in categorias_validas:
            categoria = None
        
        # Validar data
        try:
            if data_str:
                data_transacao = datetime.strptime(data_str, "%Y-%m-%d").date()
            else:
                data_transacao = transacao.data
        except ValueError:
            flash("Data inválida.", "danger")
            return redirect(url_for("editar_transacao", transacao_id=transacao_id))
        
        # Atualizar transação
        transacao.descricao = descricao
        transacao.valor = valor
        transacao.categoria = categoria if categoria else None
        transacao.data = data_transacao
        
        try:
            db.session.commit()
            flash("Transação atualizada com sucesso!", "success")
            return redirect(url_for("home"))
        except Exception as e:
            db.session.rollback()
            flash("Erro ao atualizar transação. Tente novamente.", "danger")
    
    # Preparar categorias para o formulário
    if transacao.tipo == "receita":
        categorias = CATEGORIAS_RECEITAS
    else:
        categorias = CATEGORIAS_DESPESAS
    
    return render_template(
        "editar_transacao.html",
        user=user,
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        transacao=transacao,
        categorias=categorias
    )


@app.route('/excluir_transacao/<int:transacao_id>', methods=["POST"])
@require_login
def excluir_transacao(transacao_id):
    user = User.query.get(session["user_id"])
    transacao = Transacao.query.get_or_404(transacao_id)
    
    # Verificar se a transação pertence ao usuário
    if transacao.user_id != user.id:
        flash("Você não tem permissão para excluir esta transação.", "danger")
        return redirect(url_for("home"))
    
    try:
        db.session.delete(transacao)
        db.session.commit()
        flash("Transação excluída com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao excluir transação. Tente novamente.", "danger")
    
    return redirect(url_for("home"))


@app.route('/extrato')
@require_login
def extrato():
    """Extrato completo com receitas e despesas"""
    user = User.query.get(session["user_id"])
    
    # Buscar parâmetros de filtro (opcional)
    data_inicio_str = request.args.get("data_inicio", "")
    data_fim_str = request.args.get("data_fim", "")
    busca = request.args.get("busca", "").strip()
    categoria = request.args.get("categoria", "").strip()
    
    # Query base (otimizada com índices)
    query = Transacao.query.filter_by(user_id=user.id)
    
    # Aplicar filtros de data se fornecidos
    if data_inicio_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
            query = query.filter(Transacao.data >= data_inicio)
        except ValueError:
            flash("Data de início inválida.", "danger")
    
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            query = query.filter(Transacao.data <= data_fim)
        except ValueError:
            flash("Data de fim inválida.", "danger")
    
    # Aplicar filtro de busca (descrição)
    if busca:
        query = query.filter(Transacao.descricao.ilike(f"%{busca}%"))
    
    # Aplicar filtro de categoria
    if categoria:
        query = query.filter(Transacao.categoria == categoria)
    
    # Paginação
    page, per_page, offset = get_page_args(page_parameter='page', per_page_parameter='per_page')
    per_page = min(per_page or 20, 100)  # Máximo 100 por página
    
    # Total de registros (antes da paginação)
    total = query.count()
    
    # Ordenar por data (mais recente primeiro) e aplicar paginação
    transacoes = query.order_by(Transacao.data.desc(), Transacao.created_at.desc()).offset(offset).limit(per_page).all()
    
    # Calcular totais (de todas as transações, não apenas da página)
    query_totais = Transacao.query.filter_by(user_id=user.id)
    if data_inicio_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
            query_totais = query_totais.filter(Transacao.data >= data_inicio)
        except ValueError:
            pass
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            query_totais = query_totais.filter(Transacao.data <= data_fim)
        except ValueError:
            pass
    if busca:
        query_totais = query_totais.filter(Transacao.descricao.ilike(f"%{busca}%"))
    if categoria:
        query_totais = query_totais.filter(Transacao.categoria == categoria)
    
    todas_transacoes = query_totais.all()
    receitas_total = sum(t.valor for t in todas_transacoes if t.tipo == "receita")
    despesas_total = sum(t.valor for t in todas_transacoes if t.tipo == "despesa")
    saldo_total = receitas_total - despesas_total
    
    # Paginação
    pagination = Pagination(
        page=page,
        per_page=per_page,
        total=total,
        css_framework='bootstrap5',
        record_name='transações',
        format_total=True,
        format_number=True
    )
    
    # Buscar todas as categorias usadas pelo usuário
    todas_categorias = db.session.query(Transacao.categoria).filter_by(
        user_id=user.id
    ).distinct().all()
    categorias_lista = [cat[0] for cat in todas_categorias if cat[0]]
    
    return render_template(
        "extrato.html",
        user=user,
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        transacoes=transacoes,
        pagination=pagination,
        tipo_filtro="completo",
        receitas_total=receitas_total,
        despesas_total=despesas_total,
        saldo_total=saldo_total,
        data_inicio=data_inicio_str,
        data_fim=data_fim_str,
        busca=busca,
        categoria_selecionada=categoria,
        categorias=categorias_lista
    )


@app.route('/extrato/receitas')
@require_login
def extrato_receitas():
    """Extrato apenas de receitas"""
    user = User.query.get(session["user_id"])
    
    # Buscar parâmetros de filtro (opcional)
    data_inicio_str = request.args.get("data_inicio", "")
    data_fim_str = request.args.get("data_fim", "")
    busca = request.args.get("busca", "").strip()
    categoria = request.args.get("categoria", "").strip()
    
    # Query base - apenas receitas
    query = Transacao.query.filter_by(user_id=user.id, tipo="receita")
    
    # Aplicar filtros de data se fornecidos
    if data_inicio_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
            query = query.filter(Transacao.data >= data_inicio)
        except ValueError:
            flash("Data de início inválida.", "danger")
    
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            query = query.filter(Transacao.data <= data_fim)
        except ValueError:
            flash("Data de fim inválida.", "danger")
    
    # Aplicar filtro de busca
    if busca:
        query = query.filter(Transacao.descricao.ilike(f"%{busca}%"))
    
    # Aplicar filtro de categoria
    if categoria:
        query = query.filter(Transacao.categoria == categoria)
    
    # Paginação
    page, per_page, offset = get_page_args(page_parameter='page', per_page_parameter='per_page')
    per_page = min(per_page or 20, 100)  # Máximo 100 por página
    
    # Total de registros (antes da paginação)
    total = query.count()
    
    # Ordenar por data (mais recente primeiro) e aplicar paginação
    transacoes = query.order_by(Transacao.data.desc(), Transacao.created_at.desc()).offset(offset).limit(per_page).all()
    
    # Calcular total (de todas as transações, não apenas da página)
    query_totais = Transacao.query.filter_by(user_id=user.id, tipo="receita")
    if data_inicio_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
            query_totais = query_totais.filter(Transacao.data >= data_inicio)
        except ValueError:
            pass
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            query_totais = query_totais.filter(Transacao.data <= data_fim)
        except ValueError:
            pass
    if busca:
        query_totais = query_totais.filter(Transacao.descricao.ilike(f"%{busca}%"))
    if categoria:
        query_totais = query_totais.filter(Transacao.categoria == categoria)
    
    todas_transacoes = query_totais.all()
    receitas_total = sum(t.valor for t in todas_transacoes)
    
    # Paginação
    pagination = Pagination(
        page=page,
        per_page=per_page,
        total=total,
        css_framework='bootstrap5',
        record_name='receitas',
        format_total=True,
        format_number=True
    )
    
    # Buscar categorias de receitas
    todas_categorias = db.session.query(Transacao.categoria).filter_by(
        user_id=user.id, tipo="receita"
    ).distinct().all()
    categorias_lista = [cat[0] for cat in todas_categorias if cat[0]]
    
    return render_template(
        "extrato.html",
        user=user,
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        transacoes=transacoes,
        pagination=pagination,
        tipo_filtro="receitas",
        receitas_total=receitas_total,
        despesas_total=0,
        saldo_total=receitas_total,
        data_inicio=data_inicio_str,
        data_fim=data_fim_str,
        busca=busca,
        categoria_selecionada=categoria,
        categorias=categorias_lista
    )


@app.route('/extrato/despesas')
@require_login
def extrato_despesas():
    """Extrato apenas de despesas"""
    user = User.query.get(session["user_id"])
    
    # Buscar parâmetros de filtro (opcional)
    data_inicio_str = request.args.get("data_inicio", "")
    data_fim_str = request.args.get("data_fim", "")
    busca = request.args.get("busca", "").strip()
    categoria = request.args.get("categoria", "").strip()
    
    # Query base - apenas despesas
    query = Transacao.query.filter_by(user_id=user.id, tipo="despesa")
    
    # Aplicar filtros de data se fornecidos
    if data_inicio_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
            query = query.filter(Transacao.data >= data_inicio)
        except ValueError:
            flash("Data de início inválida.", "danger")
    
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            query = query.filter(Transacao.data <= data_fim)
        except ValueError:
            flash("Data de fim inválida.", "danger")
    
    # Aplicar filtro de busca
    if busca:
        query = query.filter(Transacao.descricao.ilike(f"%{busca}%"))
    
    # Aplicar filtro de categoria
    if categoria:
        query = query.filter(Transacao.categoria == categoria)
    
    # Paginação
    page, per_page, offset = get_page_args(page_parameter='page', per_page_parameter='per_page')
    per_page = min(per_page or 20, 100)  # Máximo 100 por página
    
    # Total de registros (antes da paginação)
    total = query.count()
    
    # Ordenar por data (mais recente primeiro) e aplicar paginação
    transacoes = query.order_by(Transacao.data.desc(), Transacao.created_at.desc()).offset(offset).limit(per_page).all()
    
    # Calcular total (de todas as transações, não apenas da página)
    query_totais = Transacao.query.filter_by(user_id=user.id, tipo="despesa")
    if data_inicio_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
            query_totais = query_totais.filter(Transacao.data >= data_inicio)
        except ValueError:
            pass
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            query_totais = query_totais.filter(Transacao.data <= data_fim)
        except ValueError:
            pass
    if busca:
        query_totais = query_totais.filter(Transacao.descricao.ilike(f"%{busca}%"))
    if categoria:
        query_totais = query_totais.filter(Transacao.categoria == categoria)
    
    todas_transacoes = query_totais.all()
    despesas_total = sum(t.valor for t in todas_transacoes)
    
    # Paginação
    pagination = Pagination(
        page=page,
        per_page=per_page,
        total=total,
        css_framework='bootstrap5',
        record_name='despesas',
        format_total=True,
        format_number=True
    )
    
    # Buscar categorias de despesas
    todas_categorias = db.session.query(Transacao.categoria).filter_by(
        user_id=user.id, tipo="despesa"
    ).distinct().all()
    categorias_lista = [cat[0] for cat in todas_categorias if cat[0]]
    
    return render_template(
        "extrato.html",
        user=user,
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        transacoes=transacoes,
        pagination=pagination,
        tipo_filtro="despesas",
        receitas_total=0,
        despesas_total=despesas_total,
        saldo_total=-despesas_total,
        data_inicio=data_inicio_str,
        data_fim=data_fim_str,
        busca=busca,
        categoria_selecionada=categoria,
        categorias=categorias_lista
    )


@app.route('/perfil', methods=["GET", "POST"])
@require_login
def perfil():
    """Página de perfil do usuário"""
    user = User.query.get(session["user_id"])
    
    if request.method == "POST":
        # Verificar qual ação foi solicitada
        action = request.form.get("action", "")
        
        if action == "atualizar_dados":
            # Atualizar dados pessoais
            nome = request.form.get("nome", "").strip()
            email = request.form.get("email", "").strip()
            
            if not nome or not email:
                flash("Nome e email são obrigatórios.", "danger")
                return redirect(url_for("perfil"))
            
            # Validar formato do email
            if not validar_email(email):
                flash("Por favor, insira um email válido.", "danger")
                return redirect(url_for("perfil"))
            
            # Verificar se o email já está em uso por outro usuário
            existing_user = User.query.filter_by(email=email).first()
            if existing_user and existing_user.id != user.id:
                flash("Este email já está cadastrado por outro usuário.", "danger")
                return redirect(url_for("perfil"))
            
            user.nome = nome
            user.email = email
            
            try:
                db.session.commit()
                flash("Dados atualizados com sucesso!", "success")
            except Exception as e:
                db.session.rollback()
                flash("Erro ao atualizar dados. Tente novamente.", "danger")
        
        elif action == "alterar_senha":
            # Alterar senha
            senha_atual = request.form.get("senha_atual", "")
            nova_senha = request.form.get("nova_senha", "")
            confirmar_senha = request.form.get("confirmar_senha", "")
            
            if not senha_atual or not nova_senha or not confirmar_senha:
                flash("Todos os campos de senha são obrigatórios.", "danger")
                return redirect(url_for("perfil"))
            
            # Verificar senha atual
            if not user.check_password(senha_atual):
                flash("Senha atual incorreta.", "danger")
                return redirect(url_for("perfil"))
            
            # Validar nova senha
            if len(nova_senha) < 6:
                flash("A nova senha deve ter pelo menos 6 caracteres.", "danger")
                return redirect(url_for("perfil"))
            
            if nova_senha != confirmar_senha:
                flash("As senhas não coincidem.", "danger")
                return redirect(url_for("perfil"))
            
            # Verificar se a nova senha é diferente da atual
            if user.check_password(nova_senha):
                flash("A nova senha deve ser diferente da senha atual.", "warning")
                return redirect(url_for("perfil"))
            
            # Atualizar senha
            user.set_password(nova_senha)
            
            try:
                db.session.commit()
                flash("Senha alterada com sucesso!", "success")
            except Exception as e:
                db.session.rollback()
                flash("Erro ao alterar senha. Tente novamente.", "danger")
        
        elif action == "upload_foto":
            # Upload de foto de perfil
            if 'foto' not in request.files:
                flash("Nenhum arquivo selecionado.", "danger")
                return redirect(url_for("perfil"))
            
            file = request.files['foto']
            
            if file.filename == '':
                flash("Nenhum arquivo selecionado.", "danger")
                return redirect(url_for("perfil"))
            
            if file and allowed_file(file.filename):
                # Gerar nome único para o arquivo
                filename = secure_filename(file.filename)
                ext = filename.rsplit('.', 1)[1].lower()
                unique_filename = f"{user.id}_{uuid.uuid4().hex[:8]}.{ext}"
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
                
                # Salvar arquivo temporariamente
                file.save(filepath)
                
                # Validar se é realmente uma imagem válida
                if not validate_image_file(filepath):
                    os.remove(filepath)
                    flash("Arquivo inválido. Por favor, envie uma imagem válida.", "danger")
                    return redirect(url_for("perfil"))
                
                # Redimensionar imagem (máximo 800x800px)
                if not resize_image(filepath, max_size=(800, 800), quality=85):
                    os.remove(filepath)
                    flash("Erro ao processar imagem. Tente novamente.", "danger")
                    return redirect(url_for("perfil"))
                
                # Remover foto antiga se existir
                if user.foto_perfil:
                    old_filepath = os.path.join(app.config['UPLOAD_FOLDER'], user.foto_perfil)
                    if os.path.exists(old_filepath):
                        try:
                            os.remove(old_filepath)
                        except:
                            pass
                
                # Atualizar banco de dados
                user.foto_perfil = unique_filename
                
                try:
                    db.session.commit()
                    flash("Foto de perfil atualizada com sucesso!", "success")
                except Exception as e:
                    db.session.rollback()
                    if os.path.exists(filepath):
                        os.remove(filepath)
                    flash("Erro ao atualizar foto. Tente novamente.", "danger")
            else:
                flash("Formato de arquivo não permitido. Use PNG, JPG, JPEG, GIF ou WEBP.", "danger")
        
        elif action == "remover_foto":
            # Remover foto de perfil
            if user.foto_perfil:
                old_filepath = os.path.join(app.config['UPLOAD_FOLDER'], user.foto_perfil)
                if os.path.exists(old_filepath):
                    try:
                        os.remove(old_filepath)
                    except:
                        pass
                
                user.foto_perfil = None
                
                try:
                    db.session.commit()
                    flash("Foto de perfil removida com sucesso!", "success")
                except Exception as e:
                    db.session.rollback()
                    flash("Erro ao remover foto. Tente novamente.", "danger")
            else:
                flash("Você não possui foto de perfil para remover.", "info")
        
        return redirect(url_for("perfil"))
    
    return render_template(
        "perfil.html",
        user=user,
        foto_url=get_user_foto_url(user),
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user)
    )


@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """Servir arquivos de upload"""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/recorrentes', methods=["GET", "POST"])
@require_login
def recorrentes():
    """Redireciona para contas a pagar com filtro de recorrentes"""
    return redirect(url_for("contas_pagar", tipo="recorrentes"))


@app.route('/add_recorrente', methods=["POST"])
@require_login
def add_recorrente():
    """Adiciona uma nova conta recorrente"""
    user = User.query.get(session["user_id"])
    
    descricao = request.form.get("descricao", "").strip()
    valor_str = request.form.get("valor", "").strip()
    dia_vencimento_str = request.form.get("dia_vencimento", "").strip()
    frequencia = request.form.get("frequencia", "").strip()
    data_inicio_str = request.form.get("data_inicio", "").strip()
    data_fim_str = request.form.get("data_fim", "").strip() or None
    ativo = request.form.get("ativo") == "on"
    
    # Validações
    if not descricao:
        flash("Descrição é obrigatória.", "danger")
        return redirect(url_for("recorrentes"))
    
    try:
        valor = float(valor_str)
        if valor <= 0:
            flash("O valor deve ser maior que zero.", "danger")
            return redirect(url_for("recorrentes"))
    except (ValueError, TypeError):
        flash("Valor inválido.", "danger")
        return redirect(url_for("recorrentes"))
    
    try:
        dia_vencimento = int(dia_vencimento_str)
        if dia_vencimento < 1 or dia_vencimento > 31:
            flash("Dia de vencimento deve estar entre 1 e 31.", "danger")
            return redirect(url_for("recorrentes"))
    except (ValueError, TypeError):
        flash("Dia de vencimento inválido.", "danger")
        return redirect(url_for("recorrentes"))
    
    frequencias_validas = ['mensal', 'semanal', 'quinzenal', 'bimestral', 'trimestral', 'semestral', 'anual']
    if frequencia not in frequencias_validas:
        flash("Frequência inválida.", "danger")
        return redirect(url_for("recorrentes"))
    
    try:
        data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        flash("Data de início inválida.", "danger")
        return redirect(url_for("recorrentes"))
    
    data_fim = None
    if data_fim_str:
        try:
            data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
            if data_fim < data_inicio:
                flash("Data de fim deve ser posterior à data de início.", "danger")
                return redirect(url_for("recorrentes"))
        except (ValueError, TypeError):
            flash("Data de fim inválida.", "danger")
            return redirect(url_for("recorrentes"))
    
    # Criar conta recorrente
    novo_recorrente = Recorrente(
        user_id=user.id,
        descricao=descricao,
        valor=valor,
        dia_vencimento=dia_vencimento,
        frequencia=frequencia,
        ativo=ativo,
        data_inicio=data_inicio,
        data_fim=data_fim
    )
    
    try:
        db.session.add(novo_recorrente)
        db.session.commit()
        flash("Conta recorrente adicionada com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao adicionar conta recorrente. Tente novamente.", "danger")
    
    return redirect(url_for("recorrentes"))


@app.route('/editar_recorrente/<int:recorrente_id>', methods=["GET", "POST"])
@require_login
def editar_recorrente(recorrente_id):
    """Edita uma conta recorrente"""
    user = User.query.get(session["user_id"])
    recorrente = Recorrente.query.get_or_404(recorrente_id)
    
    # Verificar se a conta recorrente pertence ao usuário
    if recorrente.user_id != user.id:
        flash("Você não tem permissão para editar esta conta recorrente.", "danger")
        return redirect(url_for("recorrentes"))
    
    if request.method == "POST":
        descricao = request.form.get("descricao", "").strip()
        valor_str = request.form.get("valor", "").strip()
        dia_vencimento_str = request.form.get("dia_vencimento", "").strip()
        frequencia = request.form.get("frequencia", "").strip()
        data_inicio_str = request.form.get("data_inicio", "").strip()
        data_fim_str = request.form.get("data_fim", "").strip() or None
        ativo = request.form.get("ativo") == "on"
        
        # Validações (mesmas do add)
        if not descricao:
            flash("Descrição é obrigatória.", "danger")
            return redirect(url_for("editar_recorrente", recorrente_id=recorrente_id))
        
        try:
            valor = float(valor_str)
            if valor <= 0:
                flash("O valor deve ser maior que zero.", "danger")
                return redirect(url_for("editar_recorrente", recorrente_id=recorrente_id))
        except (ValueError, TypeError):
            flash("Valor inválido.", "danger")
            return redirect(url_for("editar_recorrente", recorrente_id=recorrente_id))
        
        try:
            dia_vencimento = int(dia_vencimento_str)
            if dia_vencimento < 1 or dia_vencimento > 31:
                flash("Dia de vencimento deve estar entre 1 e 31.", "danger")
                return redirect(url_for("editar_recorrente", recorrente_id=recorrente_id))
        except (ValueError, TypeError):
            flash("Dia de vencimento inválido.", "danger")
            return redirect(url_for("editar_recorrente", recorrente_id=recorrente_id))
        
        frequencias_validas = ['mensal', 'semanal', 'quinzenal', 'bimestral', 'trimestral', 'semestral', 'anual']
        if frequencia not in frequencias_validas:
            flash("Frequência inválida.", "danger")
            return redirect(url_for("editar_recorrente", recorrente_id=recorrente_id))
        
        try:
            data_inicio = datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            flash("Data de início inválida.", "danger")
            return redirect(url_for("editar_recorrente", recorrente_id=recorrente_id))
        
        data_fim = None
        if data_fim_str:
            try:
                data_fim = datetime.strptime(data_fim_str, "%Y-%m-%d").date()
                if data_fim < data_inicio:
                    flash("Data de fim deve ser posterior à data de início.", "danger")
                    return redirect(url_for("editar_recorrente", recorrente_id=recorrente_id))
            except (ValueError, TypeError):
                flash("Data de fim inválida.", "danger")
                return redirect(url_for("editar_recorrente", recorrente_id=recorrente_id))
        
        # Atualizar conta recorrente
        recorrente.descricao = descricao
        recorrente.valor = valor
        recorrente.dia_vencimento = dia_vencimento
        recorrente.frequencia = frequencia
        recorrente.ativo = ativo
        recorrente.data_inicio = data_inicio
        recorrente.data_fim = data_fim
        
        try:
            db.session.commit()
            flash("Conta recorrente atualizada com sucesso!", "success")
            return redirect(url_for("recorrentes"))
        except Exception as e:
            db.session.rollback()
            flash("Erro ao atualizar conta recorrente. Tente novamente.", "danger")
    
    # Preparar dados para o template
    frequencias_validas = ['mensal', 'semanal', 'quinzenal', 'bimestral', 'trimestral', 'semestral', 'anual']
    
    return render_template(
        "editar_recorrente.html",
        user=user,
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        recorrente=recorrente,
        frequencias=frequencias_validas
    )


@app.route('/excluir_recorrente/<int:recorrente_id>', methods=["POST"])
@require_login
def excluir_recorrente(recorrente_id):
    """Exclui uma conta recorrente"""
    user = User.query.get(session["user_id"])
    recorrente = Recorrente.query.get_or_404(recorrente_id)
    
    # Verificar se a conta recorrente pertence ao usuário
    if recorrente.user_id != user.id:
        flash("Você não tem permissão para excluir esta conta recorrente.", "danger")
        return redirect(url_for("recorrentes"))
    
    try:
        db.session.delete(recorrente)
        db.session.commit()
        flash("Conta recorrente excluída com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao excluir conta recorrente. Tente novamente.", "danger")
    
    return redirect(url_for("recorrentes"))


@app.route('/gerar_conta_recorrente/<int:recorrente_id>', methods=["POST"])
@require_login
def gerar_conta_recorrente(recorrente_id):
    """Gera uma conta a pagar a partir de uma conta recorrente"""
    user = User.query.get(session["user_id"])
    recorrente = Recorrente.query.get_or_404(recorrente_id)
    
    # Verificar se a conta recorrente pertence ao usuário
    if recorrente.user_id != user.id:
        flash("Você não tem permissão para gerar conta desta recorrente.", "danger")
        return redirect(url_for("recorrentes"))
    
    # Verificar se está ativa
    if not recorrente.ativo:
        flash("Esta conta recorrente está inativa.", "warning")
        return redirect(url_for("recorrentes"))
    
    # Calcular próxima data de vencimento
    proxima_data = calcular_proxima_data_vencimento(recorrente)
    
    if not proxima_data:
        flash("Não é possível gerar mais contas para esta recorrente (data de fim atingida).", "warning")
        return redirect(url_for("recorrentes"))
    
    # Verificar se já existe uma conta a pagar com esta descrição e data
    conta_existente = ContaPagar.query.filter_by(
        user_id=user.id,
        descricao=recorrente.descricao,
        data_vencimento=proxima_data,
        paga=False
    ).first()
    
    if conta_existente:
        flash(f"Já existe uma conta a pagar para '{recorrente.descricao}' com vencimento em {proxima_data.strftime('%d/%m/%Y')}.", "warning")
        return redirect(url_for("recorrentes"))
    
    # Criar conta a pagar
    nova_conta = ContaPagar(
        user_id=user.id,
        descricao=recorrente.descricao,
        valor=recorrente.valor,
        data_vencimento=proxima_data,
        paga=False
    )
    
    # Atualizar última data gerada
    recorrente.ultima_gerada = proxima_data
    
    try:
        db.session.add(nova_conta)
        db.session.commit()
        flash(f"Conta a pagar gerada com sucesso! Vencimento: {proxima_data.strftime('%d/%m/%Y')}", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao gerar conta a pagar. Tente novamente.", "danger")
    
    return redirect(url_for("recorrentes"))


@app.route('/toggle_recorrente/<int:recorrente_id>', methods=["POST"])
@require_login
def toggle_recorrente(recorrente_id):
    """Ativa/desativa uma conta recorrente"""
    user = User.query.get(session["user_id"])
    recorrente = Recorrente.query.get_or_404(recorrente_id)
    
    # Verificar se a conta recorrente pertence ao usuário
    if recorrente.user_id != user.id:
        flash("Você não tem permissão para alterar esta conta recorrente.", "danger")
        return redirect(url_for("recorrentes"))
    
    # Alternar status ativo
    recorrente.ativo = not recorrente.ativo
    
    try:
        db.session.commit()
        status = "ativada" if recorrente.ativo else "desativada"
        flash(f"Conta recorrente {status} com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao alterar status da conta recorrente. Tente novamente.", "danger")
    
    return redirect(url_for("recorrentes"))


@app.route('/metas')
@require_login
def metas():
    """Página para listar e gerenciar metas"""
    user = User.query.get(session["user_id"])
    
    # Verificar e atualizar status das metas que já foram concluídas
    metas_usuario = Meta.query.filter_by(user_id=user.id).all()
    hoje = date.today()
    
    for meta in metas_usuario:
        # Atualizar status se valor_atual >= valor_objetivo
        if meta.valor_atual >= meta.valor_objetivo and meta.status != 'concluida':
            meta.status = 'concluida'
            try:
                db.session.commit()
            except Exception as e:
                db.session.rollback()
        # Marcar como concluída se data limite passou (opcional)
        # elif meta.data_limite and meta.data_limite < hoje and meta.status == 'ativa':
        #     meta.status = 'concluida'
        #     try:
        #         db.session.commit()
        #     except Exception as e:
        #         db.session.rollback()
    
    # Paginação
    page, per_page, offset = get_page_args(page_parameter='page', per_page_parameter='per_page')
    per_page = min(per_page or 20, 100)  # Máximo 100 por página
    
    # Query base (otimizada com índices)
    query = Meta.query.filter_by(user_id=user.id)
    
    # Total de registros (antes da paginação)
    total = query.count()
    
    # Reordenar: ativas primeiro, depois concluídas e aplicar paginação
    metas_usuario = query.order_by(
        Meta.status.asc(),  # 'ativa' vem antes de 'concluida'
        Meta.created_at.desc()
    ).offset(offset).limit(per_page).all()
    
    # Paginação
    pagination = Pagination(
        page=page,
        per_page=per_page,
        total=total,
        css_framework='bootstrap5',
        record_name='metas',
        format_total=True,
        format_number=True
    )
    
    return render_template(
        "metas.html",
        user=user,
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        metas=metas_usuario,
        pagination=pagination
    )


@app.route('/add_meta', methods=["POST"])
@require_login
def add_meta():
    """Adiciona uma nova meta de economia"""
    user_id = session["user_id"]
    
    nome = request.form.get("nome", "").strip()
    valor_objetivo_str = request.form.get("valor_objetivo", "").strip()
    valor_inicial_str = request.form.get("valor_inicial", "0").strip()
    data_limite_str = request.form.get("data_limite", "").strip()
    
    if not nome or not valor_objetivo_str:
        flash("Nome e Valor Objetivo são obrigatórios.", "danger")
        return redirect(url_for("metas"))
    
    try:
        valor_objetivo = float(valor_objetivo_str)
        valor_inicial = float(valor_inicial_str) if valor_inicial_str else 0.0
        if valor_objetivo <= 0:
            raise ValueError("Valor objetivo deve ser positivo.")
        if valor_inicial < 0:
            raise ValueError("Valor inicial não pode ser negativo.")
        if valor_inicial > valor_objetivo:
            flash("O valor inicial não pode ser maior que o valor objetivo.", "danger")
            return redirect(url_for("metas"))
    except (ValueError, TypeError):
        flash("Valores inválidos.", "danger")
        return redirect(url_for("metas"))
    
    data_limite = None
    if data_limite_str:
        try:
            data_limite = datetime.strptime(data_limite_str, "%Y-%m-%d").date()
            # Validar se a data limite não é no passado
            if data_limite < date.today():
                flash("A data limite não pode ser no passado.", "danger")
                return redirect(url_for("metas"))
        except ValueError:
            flash("Data limite inválida.", "danger")
            return redirect(url_for("metas"))
            
    # Verificar se a meta já está concluída com o valor inicial
    status_inicial = 'concluida' if valor_inicial >= valor_objetivo else 'ativa'
    
    nova_meta = Meta(
        user_id=user_id,
        nome=nome,
        valor_objetivo=valor_objetivo,
        valor_atual=valor_inicial,
        data_limite=data_limite,
        status=status_inicial
    )
    
    try:
        db.session.add(nova_meta)
        db.session.commit()
        flash("Meta criada com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao criar meta. Tente novamente.", "danger")
        
    return redirect(url_for("metas"))


@app.route('/add_valor_meta/<int:meta_id>', methods=["POST"])
@require_login
def add_valor_meta(meta_id):
    """Adiciona valor a uma meta existente"""
    user_id = session["user_id"]
    meta = Meta.query.get_or_404(meta_id)
    
    if meta.user_id != user_id:
        flash("Você não tem permissão para alterar esta meta.", "danger")
        return redirect(url_for("metas"))
        
    valor_str = request.form.get("valor", "").strip()
    
    try:
        valor = float(valor_str)
        if valor <= 0:
            flash("O valor a adicionar deve ser maior que zero.", "danger")
            return redirect(url_for("metas"))
    except (ValueError, TypeError):
        flash("Valor inválido.", "danger")
        return redirect(url_for("metas"))
    
    # Verificar se a meta já está concluída
    if meta.status == 'concluida':
        flash("Esta meta já foi concluída. Não é possível adicionar mais valores.", "warning")
        return redirect(url_for("metas"))
    
    # Validar se o valor não ultrapassa o objetivo
    valor_total = meta.valor_atual + valor
    if valor_total > meta.valor_objetivo:
        flash(f"O valor a adicionar ultrapassa o objetivo da meta. Valor máximo permitido: R$ {meta.valor_objetivo - meta.valor_atual:.2f}", "danger")
        return redirect(url_for("metas"))
        
    # Adicionar valor à meta
    meta.valor_atual += valor
    
    # Atualizar status da meta se atingiu o objetivo
    if meta.valor_atual >= meta.valor_objetivo:
        meta.valor_atual = meta.valor_objetivo  # Garantir que não ultrapasse
        meta.status = 'concluida'
    
    # Criar uma transação de despesa para registrar a saída do dinheiro
    transacao_despesa = Transacao(
        user_id=user_id,
        tipo="despesa",
        descricao=f"Aplicação na meta: {meta.nome}",
        valor=valor,
        categoria="Metas", # Categoria específica para metas
        data=date.today()
    )
    
    try:
        db.session.add(transacao_despesa)
        db.session.commit()
        if meta.status == 'concluida':
            flash(f"R$ {valor:.2f} adicionados à meta '{meta.nome}' com sucesso! Meta concluída! 🎉", "success")
        else:
            flash(f"R$ {valor:.2f} adicionados à meta '{meta.nome}' com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao adicionar valor à meta. Tente novamente.", "danger")
        
    return redirect(url_for("metas"))


@app.route('/editar_meta/<int:meta_id>', methods=["GET", "POST"])
@require_login
def editar_meta(meta_id):
    """Edita uma meta existente"""
    user_id = session["user_id"]
    meta = Meta.query.get_or_404(meta_id)
    
    if meta.user_id != user_id:
        flash("Você não tem permissão para editar esta meta.", "danger")
        return redirect(url_for("metas"))
    
    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        valor_objetivo_str = request.form.get("valor_objetivo", "").strip()
        data_limite_str = request.form.get("data_limite", "").strip()
        
        # Validações
        if not nome or not valor_objetivo_str:
            flash("Nome e Valor Objetivo são obrigatórios.", "danger")
            return redirect(url_for("editar_meta", meta_id=meta_id))
        
        try:
            valor_objetivo = float(valor_objetivo_str)
            if valor_objetivo <= 0:
                flash("Valor objetivo deve ser positivo.", "danger")
                return redirect(url_for("editar_meta", meta_id=meta_id))
            
            # Validar se valor_atual não ultrapassa novo valor_objetivo
            if meta.valor_atual > valor_objetivo:
                flash("O valor atual da meta não pode ser maior que o valor objetivo.", "danger")
                return redirect(url_for("editar_meta", meta_id=meta_id))
        except (ValueError, TypeError):
            flash("Valor objetivo inválido.", "danger")
            return redirect(url_for("editar_meta", meta_id=meta_id))
        
        data_limite = None
        if data_limite_str:
            try:
                data_limite = datetime.strptime(data_limite_str, "%Y-%m-%d").date()
                # Validar se a data limite não é no passado
                if data_limite < date.today():
                    flash("A data limite não pode ser no passado.", "danger")
                    return redirect(url_for("editar_meta", meta_id=meta_id))
            except ValueError:
                flash("Data limite inválida.", "danger")
                return redirect(url_for("editar_meta", meta_id=meta_id))
        
        # Atualizar meta
        meta.nome = nome
        meta.valor_objetivo = valor_objetivo
        meta.data_limite = data_limite
        
        # Atualizar status se necessário
        if meta.valor_atual >= valor_objetivo and meta.status != 'concluida':
            meta.status = 'concluida'
        elif meta.valor_atual < valor_objetivo and meta.status == 'concluida':
            meta.status = 'ativa'
        
        try:
            db.session.commit()
            flash("Meta atualizada com sucesso!", "success")
            return redirect(url_for("metas"))
        except Exception as e:
            db.session.rollback()
            flash("Erro ao atualizar meta. Tente novamente.", "danger")
    
    user = User.query.get(user_id)
    return render_template(
        "editar_meta.html",
        user_name=user.nome,
        user_foto_url=get_user_foto_url(user),
        meta=meta,
        data_hoje=date.today()
    )


@app.route('/excluir_meta/<int:meta_id>', methods=["POST"])
@require_login
def excluir_meta(meta_id):
    """Exclui uma meta"""
    user_id = session["user_id"]
    meta = Meta.query.get_or_404(meta_id)
    
    if meta.user_id != user_id:
        flash("Você não tem permissão para excluir esta meta.", "danger")
        return redirect(url_for("metas"))
        
    try:
        db.session.delete(meta)
        db.session.commit()
        flash("Meta excluída com sucesso!", "success")
    except Exception as e:
        db.session.rollback()
        flash("Erro ao excluir meta. Tente novamente.", "danger")
        
    return redirect(url_for("metas"))


def atualizar_banco_dados():
    """Atualiza o banco de dados: renomeia cobranca para conta_pagar e cria valor_receber"""
    with app.app_context():
        try:
            # Criar todas as tabelas primeiro (se não existirem)
            db.create_all()
            
            from sqlalchemy import inspect, text
            inspector = inspect(db.engine)
            table_names = inspector.get_table_names()
            
            # Verificar se a tabela transacao existe e adicionar coluna categoria se necessário
            if 'transacao' in table_names:
                columns = [col['name'] for col in inspector.get_columns('transacao')]
                if 'categoria' not in columns:
                    with db.engine.begin() as conn:
                        conn.execute(text('ALTER TABLE transacao ADD COLUMN categoria VARCHAR(50)'))
                    logger.info("Coluna 'categoria' adicionada com sucesso ao banco de dados")
            
            # Migração: renomear tabela cobranca para conta_pagar se existir
            # SQLite não suporta RENAME COLUMN diretamente, então vamos migrar os dados
            if 'cobranca' in table_names and 'conta_pagar' not in table_names:
                try:
                    with db.engine.begin() as conn:
                        # Criar nova tabela com estrutura correta
                        conn.execute(text('''
                            CREATE TABLE conta_pagar (
                                id INTEGER PRIMARY KEY,
                                user_id INTEGER NOT NULL,
                                descricao VARCHAR(200) NOT NULL,
                                valor FLOAT NOT NULL,
                                data_vencimento DATE NOT NULL,
                                paga BOOLEAN NOT NULL DEFAULT 0,
                                created_at DATETIME,
                                FOREIGN KEY (user_id) REFERENCES user (id)
                            )
                        '''))
                        # Migrar dados da tabela antiga para a nova
                        # Verificar se a coluna é data_recebimento ou data_vencimento
                        cobranca_columns = [col['name'] for col in inspector.get_columns('cobranca')]
                        if 'data_recebimento' in cobranca_columns:
                            conn.execute(text('''
                                INSERT INTO conta_pagar (id, user_id, descricao, valor, data_vencimento, paga, created_at)
                                SELECT id, user_id, descricao, valor, data_recebimento, paga, created_at
                            '''))
                        else:
                            # Se já tiver data_vencimento, usar diretamente
                            conn.execute(text('''
                                INSERT INTO conta_pagar (id, user_id, descricao, valor, data_vencimento, paga, created_at)
                                SELECT id, user_id, descricao, valor, data_vencimento, paga, created_at
                            '''))
                        # Remover tabela antiga
                        conn.execute(text('DROP TABLE cobranca'))
                    logger.info("Dados migrados de 'cobranca' para 'conta_pagar' com sucesso")
                except Exception as e:
                    logger.error(f"Erro ao migrar tabela cobranca: {e}", exc_info=True)
            
            # Verificar se tabela valor_receber existe (será criada pelo create_all se não existir)
            if 'valor_receber' not in table_names:
                logger.info("Tabela 'valor_receber' será criada automaticamente")
            
            # Adicionar colunas de recorrência na tabela conta_pagar se não existirem
            if 'conta_pagar' in table_names:
                conta_pagar_columns = [col['name'] for col in inspector.get_columns('conta_pagar')]
                colunas_recorrencia = {
                    'recorrente': 'BOOLEAN NOT NULL DEFAULT 0',
                    'frequencia': 'VARCHAR(20)',
                    'dia_vencimento': 'INTEGER',
                    'ativo': 'BOOLEAN',
                    'data_fim': 'DATE',
                    'ultima_gerada': 'DATE'
                }
                for coluna, tipo in colunas_recorrencia.items():
                    if coluna not in conta_pagar_columns:
                        try:
                            with db.engine.begin() as conn:
                                conn.execute(text(f'ALTER TABLE conta_pagar ADD COLUMN {coluna} {tipo}'))
                            logger.info(f"Coluna '{coluna}' adicionada à tabela 'conta_pagar' com sucesso")
                        except Exception as e:
                            logger.warning(f"Erro ao adicionar coluna {coluna}: {e}")
            
            # Adicionar coluna foto_perfil se não existir
            if 'user' in table_names:
                user_columns = [col['name'] for col in inspector.get_columns('user')]
                if 'foto_perfil' not in user_columns:
                    try:
                        with db.engine.begin() as conn:
                            conn.execute(text('ALTER TABLE user ADD COLUMN foto_perfil VARCHAR(200)'))
                        logger.info("Coluna 'foto_perfil' adicionada com sucesso ao banco de dados")
                    except Exception as e:
                        logger.warning(f"Erro ao adicionar coluna foto_perfil: {e}")
            
            # Adicionar tabela de metas se não existir
            if 'meta' not in table_names:
                try:
                    # A tabela será criada pelo db.create_all() se não existir
                    logger.info("Tabela 'meta' será criada automaticamente")
                except Exception as e:
                    logger.warning(f"Erro ao verificar tabela meta: {e}")

            db.create_all() # Garante que todas as tabelas, incluindo a nova, sejam criadas

            logger.info("Verificação do banco de dados concluída")
        except Exception as e:
            logger.error(f"Erro ao verificar/atualizar banco: {e}", exc_info=True)

# Handlers de erro
@app.errorhandler(404)
def not_found(error):
    logger.warning(f"Página não encontrada: {request.url}")
    return render_template('404.html'), 404


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    logger.error(f"Erro interno do servidor: {error}", exc_info=True)
    return render_template('500.html'), 500


if __name__ == '__main__':
    with app.app_context():
        atualizar_banco_dados()
        app.run(debug=True)
