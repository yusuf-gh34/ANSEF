from flask import Flask, render_template, redirect, url_for, request, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, DateField, FloatField, SelectField, IntegerField
from wtforms.validators import InputRequired, Email, Length, NumberRange, DataRequired, Optional
from flask_login import UserMixin, LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date, timedelta
import pytz
from sqlalchemy import text, func, desc
import json
import random
import requests

# Initialisation de l'application Flask
app = Flask(__name__)
app.config['SECRET_KEY'] = 'votre_cle_secrete'
app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+pymysql://root:@localhost/suivi_nutrition'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

# Modèle utilisateur complet
class Utilisateur(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100))
    prenom = db.Column(db.String(100))
    date_naissance = db.Column(db.Date)
    sexe = db.Column(db.Enum('Homme', 'Femme'))
    taille = db.Column(db.Float)
    objectif_poids = db.Column(db.Float)
    niveau_activite = db.Column(db.String(50))
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    profil_complet = db.Column(db.Boolean, default=False)
    objectif_calorique = db.Column(db.Float, nullable=True)

# Modèle de suivi du poids
class SuiviPoids(db.Model):
    __tablename__ = 'suivi_poids'
    
    idsuivi = db.Column(db.Integer, primary_key=True)
    date_suivi = db.Column(db.Date, nullable=False, default=date.today)
    poids = db.Column(db.Float, nullable=False)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey('utilisateur.id'))
    utilisateur = db.relationship('Utilisateur', backref='suivis_poids')

# Modèles pour les repas et aliments
class Repas(db.Model):
    idrepas = db.Column(db.Integer, primary_key=True)
    type_repas = db.Column(db.String(50), nullable=False, default='Repas')
    date_repas = db.Column(db.DateTime, default=datetime.now)
    total_calories = db.Column(db.Float)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey('utilisateur.id'))
    utilisateur = db.relationship('Utilisateur', backref='repas')

class ActivitePhysique(db.Model):
    idactivite = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(100), nullable=False)
    duree = db.Column(db.Integer, nullable=False)  # en minutes
    calories_brulees = db.Column(db.Float, nullable=False)
    date_activite = db.Column(db.DateTime, default=datetime.now)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey('utilisateur.id'))
    utilisateur = db.relationship('Utilisateur', backref='activites_physiques')

class Aliment(db.Model):
    idaliment = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100))
    calories = db.Column(db.Float)
    proteines = db.Column(db.Float)
    glucides = db.Column(db.Float)
    lipides = db.Column(db.Float)
    code_barres = db.Column(db.String(50), unique=True, nullable=True)  # Code-barres EAN-13
    image_url = db.Column(db.String(500), nullable=True)  # URL de l'image du produit
    marque = db.Column(db.String(100), nullable=True)  # Marque du produit
    quantite_package = db.Column(db.String(50), nullable=True)  # Quantité du package
    source = db.Column(db.String(20), default='local')  # local, openfoodfacts
    date_ajout = db.Column(db.DateTime, default=datetime.now)

class RepasAliment(db.Model):
    idrepas = db.Column(db.Integer, db.ForeignKey('repas.idrepas'), primary_key=True)
    idaliment = db.Column(db.Integer, db.ForeignKey('aliment.idaliment'), primary_key=True)
    quantite = db.Column(db.Float)  # en grammes
    aliment = db.relationship('Aliment')
    repas = db.relationship('Repas', backref='aliments_associes')

# Modèle pour les préférences alimentaires
class PreferenceAliment(db.Model):
    __tablename__ = 'preference_aliment'
    
    idpreference = db.Column(db.Integer, primary_key=True)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey('utilisateur.id'))
    idaliment = db.Column(db.Integer, db.ForeignKey('aliment.idaliment'))
    categorie = db.Column(db.Enum('favori', 'exclu'), default='favori')
    date_ajout = db.Column(db.DateTime, default=datetime.now)
    
    utilisateur = db.relationship('Utilisateur', backref='preferences_alimentaires')
    aliment = db.relationship('Aliment')

# Modèle pour les plannings de repas
class PlanningRepas(db.Model):
    __tablename__ = 'planning_repas'
    
    idplanning = db.Column(db.Integer, primary_key=True)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey('utilisateur.id'))
    nom = db.Column(db.String(100))
    date_debut = db.Column(db.Date, nullable=False)
    date_fin = db.Column(db.Date, nullable=False)
    calories_journalieres = db.Column(db.Float)
    date_creation = db.Column(db.DateTime, default=datetime.now)
    
    utilisateur = db.relationship('Utilisateur', backref='plannings_repas')
    jours = db.relationship('JourPlanning', backref='planning', cascade='all, delete-orphan')

class JourPlanning(db.Model):
    __tablename__ = 'jour_planning'
    
    idjour = db.Column(db.Integer, primary_key=True)
    planning_id = db.Column(db.Integer, db.ForeignKey('planning_repas.idplanning'))
    numero_jour = db.Column(db.Integer)
    total_calories = db.Column(db.Float, default=0)
    repas = db.relationship('RepasPlanning', backref='jour', cascade='all, delete-orphan')

class RepasPlanning(db.Model):
    __tablename__ = 'repas_planning'
    
    idrepas_planning = db.Column(db.Integer, primary_key=True)
    jour_id = db.Column(db.Integer, db.ForeignKey('jour_planning.idjour'))
    type_repas = db.Column(db.String(50))
    ordre = db.Column(db.Integer)
    total_calories = db.Column(db.Float, default=0)
    aliments = db.relationship('AlimentPlanning', backref='repas_planning', cascade='all, delete-orphan')

class AlimentPlanning(db.Model):
    __tablename__ = 'aliment_planning'
    
    idaliment_planning = db.Column(db.Integer, primary_key=True)
    repas_planning_id = db.Column(db.Integer, db.ForeignKey('repas_planning.idrepas_planning'))
    aliment_id = db.Column(db.Integer, db.ForeignKey('aliment.idaliment'))
    quantite = db.Column(db.Float)
    calories = db.Column(db.Float)
    
    aliment = db.relationship('Aliment')

# Créer et mettre à jour les tables si nécessaire
with app.app_context():
    try:
        # Créer toutes les tables
        db.create_all()
        
        # Vérifier si la colonne objectif_calorique existe dans la table utilisateur
        try:
            result = db.session.execute(text("SHOW COLUMNS FROM utilisateur LIKE 'objectif_calorique'"))
            if not result.fetchone():
                print("Ajout de la colonne objectif_calorique...")
                db.session.execute(text("ALTER TABLE utilisateur ADD COLUMN objectif_calorique FLOAT NULL"))
                db.session.commit()
                print("Colonne objectif_calorique ajoutée avec succès!")
            else:
                print("La colonne objectif_calorique existe déjà.")
        except Exception as e:
            print(f"Erreur lors de la vérification de la colonne objectif_calorique: {e}")
        
        # Vérifier si la table preference_aliment existe
        try:
            result = db.session.execute(text("SHOW TABLES LIKE 'preference_aliment'"))
            if not result.fetchone():
                print("Création de la table preference_aliment...")
                db.session.execute(text("""
                    CREATE TABLE preference_aliment (
                        idpreference INT AUTO_INCREMENT PRIMARY KEY,
                        utilisateur_id INT,
                        idaliment INT,
                        categorie ENUM('favori', 'exclu') DEFAULT 'favori',
                        date_ajout TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (utilisateur_id) REFERENCES utilisateur(id) ON DELETE CASCADE,
                        FOREIGN KEY (idaliment) REFERENCES aliment(idaliment) ON DELETE CASCADE,
                        UNIQUE KEY unique_preference (utilisateur_id, idaliment)
                    )
                """))
                db.session.commit()
                print("Table preference_aliment créée avec succès!")
            else:
                print("La table preference_aliment existe déjà.")
        except Exception as e:
            print(f"Erreur lors de la vérification de la table preference_aliment: {e}")
        
        # Vérifier si les tables de planning existent
        tables_planning = ['planning_repas', 'jour_planning', 'repas_planning', 'aliment_planning']
        for table_name in tables_planning:
            try:
                result = db.session.execute(text(f"SHOW TABLES LIKE '{table_name}'"))
                if not result.fetchone():
                    print(f"Création de la table {table_name}...")
                    if table_name == 'planning_repas':
                        db.session.execute(text("""
                            CREATE TABLE planning_repas (
                                idplanning INT AUTO_INCREMENT PRIMARY KEY,
                                utilisateur_id INT,
                                nom VARCHAR(100),
                                date_debut DATE NOT NULL,
                                date_fin DATE NOT NULL,
                                calories_journalieres FLOAT,
                                date_creation TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                                FOREIGN KEY (utilisateur_id) REFERENCES utilisateur(id) ON DELETE CASCADE
                            )
                        """))
                    elif table_name == 'jour_planning':
                        db.session.execute(text("""
                            CREATE TABLE jour_planning (
                                idjour INT AUTO_INCREMENT PRIMARY KEY,
                                planning_id INT,
                                numero_jour INT,
                                total_calories FLOAT DEFAULT 0,
                                FOREIGN KEY (planning_id) REFERENCES planning_repas(idplanning) ON DELETE CASCADE
                            )
                        """))
                    elif table_name == 'repas_planning':
                        db.session.execute(text("""
                            CREATE TABLE repas_planning (
                                idrepas_planning INT AUTO_INCREMENT PRIMARY KEY,
                                jour_id INT,
                                type_repas VARCHAR(50),
                                ordre INT,
                                total_calories FLOAT DEFAULT 0,
                                FOREIGN KEY (jour_id) REFERENCES jour_planning(idjour) ON DELETE CASCADE
                            )
                        """))
                    elif table_name == 'aliment_planning':
                        db.session.execute(text("""
                            CREATE TABLE aliment_planning (
                                idaliment_planning INT AUTO_INCREMENT PRIMARY KEY,
                                repas_planning_id INT,
                                aliment_id INT,
                                quantite FLOAT,
                                calories FLOAT,
                                FOREIGN KEY (repas_planning_id) REFERENCES repas_planning(idrepas_planning) ON DELETE CASCADE,
                                FOREIGN KEY (aliment_id) REFERENCES aliment(idaliment) ON DELETE CASCADE
                            )
                        """))
                    db.session.commit()
                    print(f"Table {table_name} créée avec succès!")
                else:
                    print(f"La table {table_name} existe déjà.")
            except Exception as e:
                print(f"Erreur lors de la vérification de la table {table_name}: {e}")
        
        print("Tables vérifiées et prêtes!")
    except Exception as e:
        print(f"Erreur lors de la création des tables: {e}")

# Formulaire d'inscription
class InscriptionForm(FlaskForm):
    nom = StringField('Nom', validators=[InputRequired(), Length(min=2, max=100)])
    prenom = StringField('Prénom', validators=[InputRequired(), Length(min=2, max=100)])
    email = StringField('Email', validators=[InputRequired(), Email()])
    password = PasswordField('Mot de passe', validators=[InputRequired(), Length(min=8)])
    submit = SubmitField('S\'inscrire')

# Formulaire de connexion
class ConnexionForm(FlaskForm):
    email = StringField('Email', validators=[InputRequired(), Email()])
    password = PasswordField('Mot de passe', validators=[InputRequired()])
    submit = SubmitField('Se connecter')

# Formulaire de profil complet
class ProfilForm(FlaskForm):
    date_naissance = DateField('Date de naissance', 
                               format='%Y-%m-%d',
                               validators=[InputRequired()],
                               render_kw={"placeholder": "AAAA-MM-JJ"})
    sexe = SelectField('Sexe', 
                       choices=[('', 'Sélectionnez...'), ('Homme', 'Homme'), ('Femme', 'Femme')],
                       validators=[InputRequired()])
    taille = FloatField('Taille (cm)', 
                       validators=[InputRequired(), NumberRange(min=50, max=250)],
                       render_kw={"placeholder": "Ex: 175"})
    poids_actuelle = FloatField('Poids actuel (kg)', 
                               validators=[InputRequired(), NumberRange(min=20, max=300)],
                               render_kw={"placeholder": "Ex: 70"})
    objectif_poids = FloatField('Objectif de poids (kg)', 
                               validators=[InputRequired(), NumberRange(min=20, max=300)],
                               render_kw={"placeholder": "Ex: 65"})
    niveau_activite = SelectField('Niveau d\'activité', 
                                  choices=[('', 'Sélectionnez...'),
                                           ('Sédentaire', 'Sédentaire (peu ou pas d\'exercice)'),
                                           ('Légèrement actif', 'Légèrement actif (1-3 jours/semaine)'),
                                           ('Modérément actif', 'Modérément actif (3-5 jours/semaine)'),
                                           ('Très actif', 'Très actif (6-7 jours/semaine)'),
                                           ('Extrêmement actif', 'Extrêmement actif (sportif professionnel)')],
                                  validators=[InputRequired()])
    submit = SubmitField('Compléter mon profil')

# Formulaire de modification du profil
class ModifierProfilForm(FlaskForm):
    nom = StringField('Nom', validators=[InputRequired(), Length(min=2, max=100)])
    prenom = StringField('Prénom', validators=[InputRequired(), Length(min=2, max=100)])
    email = StringField('Email', validators=[InputRequired(), Email()])
    date_naissance = DateField('Date de naissance', 
                               format='%Y-%m-%d',
                               validators=[InputRequired()],
                               render_kw={"placeholder": "AAAA-MM-JJ"})
    sexe = SelectField('Sexe', 
                       choices=[('Homme', 'Homme'), ('Femme', 'Femme')],
                       validators=[InputRequired()])
    taille = FloatField('Taille (cm)', 
                       validators=[InputRequired(), NumberRange(min=50, max=250)],
                       render_kw={"placeholder": "Ex: 175"})
    poids_actuelle = FloatField('Poids actuel (kg)', 
                               validators=[InputRequired(), NumberRange(min=20, max=300)],
                               render_kw={"placeholder": "Ex: 70"})
    objectif_poids = FloatField('Objectif de poids (kg)', 
                               validators=[InputRequired(), NumberRange(min=20, max=300)],
                               render_kw={"placeholder": "Ex: 65"})
    niveau_activite = SelectField('Niveau d\'activité', 
                                  choices=[('Sédentaire', 'Sédentaire (peu ou pas d\'exercice)'),
                                           ('Légèrement actif', 'Légèrement actif (1-3 jours/semaine)'),
                                           ('Modérément actif', 'Modérément actif (3-5 jours/semaine)'),
                                           ('Très actif', 'Très actif (6-7 jours/semaine)'),
                                           ('Extrêmement actif', 'Extrêmement actif (sportif professionnel)')],
                                  validators=[InputRequired()])
    submit = SubmitField('Mettre à jour le profil')

# Formulaire de mise à jour du poids
class MettreAJourPoidsForm(FlaskForm):
    poids = FloatField('Nouveau poids (kg)', 
                      validators=[InputRequired(), NumberRange(min=20, max=300)],
                      render_kw={"placeholder": "Ex: 68.5"})
    date_suivi = DateField('Date de la pesée',
                          format='%Y-%m-%d',
                          default=date.today,
                          render_kw={"placeholder": "AAAA-MM-JJ"})
    submit = SubmitField('Enregistrer le poids')

# Formulaire pour ajouter un repas
class RepasForm(FlaskForm):
    type_repas = SelectField('Type de repas', 
                            choices=[
                                ('', 'Sélectionnez un type...'),
                                ('Petit-déjeuner', 'Petit-déjeuner'),
                                ('Déjeuner', 'Déjeuner'),
                                ('Dîner', 'Dîner'),
                                ('Collation matinale', 'Collation matinale'),
                                ('Collation après-midi', 'Collation après-midi'),
                                ('Collation soirée', 'Collation soirée'),
                                ('Entraînement avant', 'Avant l\'entraînement'),
                                ('Entraînement après', 'Après l\'entraînement'),
                                ('Autre', 'Autre')
                            ],
                            validators=[InputRequired()])
    date_repas = DateField('Date du repas',
                          format='%Y-%m-%d',
                          default=date.today,
                          render_kw={"placeholder": "AAAA-MM-JJ"})
    submit = SubmitField('Enregistrer le repas')

# Formulaire pour ajouter une activité physique
class ActiviteForm(FlaskForm):
    type_activite = SelectField('Type d\'activité', 
                               choices=[
                                   ('', 'Sélectionnez une activité...'),
                                   ('Course à pied', 'Course à pied'),
                                   ('Marche rapide', 'Marche rapide'),
                                   ('Vélo', 'Vélo'),
                                   ('Natation', 'Natation'),
                                   ('Musculation', 'Musculation'),
                                   ('Yoga', 'Yoga'),
                                   ('Pilates', 'Pilates'),
                                   ('Aérobic', 'Aérobic'),
                                   ('Danse', 'Danse'),
                                   ('Football', 'Football'),
                                   ('Basketball', 'Basketball'),
                                   ('Tennis', 'Tennis'),
                                   ('Randonnée', 'Randonnée'),
                                   ('Escalade', 'Escalade'),
                                   ('Boxe', 'Boxe'),
                                   ('Autre', 'Autre')
                               ],
                               validators=[InputRequired()])
    duree = IntegerField('Durée (minutes)', 
                        validators=[InputRequired(), NumberRange(min=1, max=500)],
                        render_kw={"placeholder": "Ex: 30"})
    intensite = SelectField('Intensité',
                           choices=[
                               ('', 'Sélectionnez l\'intensité...'),
                               ('Faible', 'Faible'),
                               ('Modérée', 'Modérée'),
                               ('Élevée', 'Élevée'),
                               ('Très élevée', 'Très élevée')
                           ],
                           validators=[InputRequired()])
    date_activite = DateField('Date de l\'activité',
                             format='%Y-%m-%d',
                             default=date.today,
                             render_kw={"placeholder": "AAAA-MM-JJ"})
    submit = SubmitField('Enregistrer l\'activité')

# Formulaire pour générer un planning
class GenererPlanningForm(FlaskForm):
    nom = StringField('Nom du planning', 
                     validators=[InputRequired(), Length(min=2, max=100)],
                     render_kw={"placeholder": "Ex: Semaine 1 - Perte de poids"})
    duree = SelectField('Durée', 
                       choices=[('7', '1 semaine (7 jours)'), 
                                ('14', '2 semaines (14 jours)'),
                                ('30', '1 mois (30 jours)')],
                       default='7',
                       validators=[InputRequired()])
    objectif = SelectField('Objectif',
                          choices=[('', 'Sélectionnez...'),
                                   ('perte', 'Perte de poids'),
                                   ('maintien', 'Maintien du poids'),
                                   ('prise', 'Prise de muscle')],
                          validators=[InputRequired()])
    preferences = SelectField('Préférences alimentaires',
                            choices=[('', 'Sélectionnez...'),
                                     ('standard', 'Standard'),
                                     ('vegetarien', 'Végétarien'),
                                     ('sans_gluten', 'Sans gluten'),
                                     ('basses_calories', 'Faible en calories')],
                            validators=[InputRequired()])
    date_debut = DateField('Date de début',
                          format='%Y-%m-%d',
                          default=date.today,
                          validators=[InputRequired()])
    submit = SubmitField('Générer le planning')

# Fonction de gestion de la connexion utilisateur
@login_manager.user_loader
def load_user(user_id):
    return Utilisateur.query.get(int(user_id))

# Fonction utilitaire pour obtenir le dernier poids
def obtenir_dernier_poids(utilisateur_id):
    """Récupère le dernier poids enregistré dans suivi_poids"""
    dernier_suivi = SuiviPoids.query.filter_by(utilisateur_id=utilisateur_id)\
                                    .order_by(SuiviPoids.date_suivi.desc())\
                                    .first()
    return dernier_suivi.poids if dernier_suivi else None

def calculer_age(date_naissance):
    """Calcule l'âge à partir de la date de naissance"""
    if date_naissance:
        today = date.today()
        return today.year - date_naissance.year - ((today.month, today.day) < (date_naissance.month, date_naissance.day))
    return None

def calculer_bmr(utilisateur):
    """Calcule le métabolisme de base (BMR) avec la formule de Mifflin-St Jeor"""
    # Récupérer le dernier poids
    dernier_poids = obtenir_dernier_poids(utilisateur.id)
    
    if not dernier_poids:
        dernier_poids = utilisateur.poids_actuelle
    
    if not all([utilisateur.sexe, dernier_poids, utilisateur.taille, utilisateur.date_naissance]):
        return None
    
    age = calculer_age(utilisateur.date_naissance)
    
    if utilisateur.sexe == 'Homme':
        bmr = 10 * dernier_poids + 6.25 * utilisateur.taille - 5 * age + 5
    else:
        bmr = 10 * dernier_poids + 6.25 * utilisateur.taille - 5 * age - 161
    
    return bmr

def calculer_tdee(utilisateur):
    """Calcule les besoins caloriques journaliers (TDEE) basés sur le niveau d'activité"""
    bmr = calculer_bmr(utilisateur)
    
    if not bmr or not utilisateur.niveau_activite:
        return None
    
    # Facteurs d'activité
    facteurs_activite = {
        'Sédentaire': 1.2,
        'Légèrement actif': 1.375,
        'Modérément actif': 1.55,
        'Très actif': 1.725,
        'Extrêmement actif': 1.9
    }
    
    facteur = facteurs_activite.get(utilisateur.niveau_activite, 1.2)
    tdee = bmr * facteur
    
    return tdee

def calculer_objectif_calorique(utilisateur):
    """Calcule l'objectif calorique basé sur l'objectif de poids"""
    if utilisateur.objectif_calorique:
        return utilisateur.objectif_calorique
    
    tdee = calculer_tdee(utilisateur)
    dernier_poids = obtenir_dernier_poids(utilisateur.id)
    
    if not dernier_poids:
        dernier_poids = utilisateur.poids_actuelle
    
    if not tdee or not utilisateur.objectif_poids or not dernier_poids:
        return None
    
    difference_poids = dernier_poids - utilisateur.objectif_poids
    
    if difference_poids > 2:
        objectif = tdee - 500
    elif difference_poids < -2:
        objectif = tdee + 500
    else:
        objectif = tdee
    
    return round(objectif)

def calculer_calories_activite(type_activite, intensite, poids):
    """Calcule les calories brûlées par minute pour une activité donnée"""
    
    met_par_activite = {
        'Course à pied': {'Faible': 7, 'Modérée': 9, 'Élevée': 12, 'Très élevée': 15},
        'Marche rapide': {'Faible': 4, 'Modérée': 5, 'Élevée': 6, 'Très élevée': 7},
        'Vélo': {'Faible': 5, 'Modérée': 7, 'Élevée': 10, 'Très élevée': 12},
        'Natation': {'Faible': 6, 'Modérée': 8, 'Élevée': 10, 'Très élevée': 12},
        'Musculation': {'Faible': 3, 'Modérée': 5, 'Élevée': 7, 'Très élevée': 9},
        'Yoga': {'Faible': 2, 'Modérée': 3, 'Élevée': 4, 'Très élevée': 5},
        'Pilates': {'Faible': 3, 'Modérée': 4, 'Élevée': 5, 'Très élevée': 6},
        'Aérobic': {'Faible': 5, 'Modérée': 7, 'Élevée': 9, 'Très élevée': 11},
        'Danse': {'Faible': 4, 'Modérée': 6, 'Élevée': 8, 'Très élevée': 10},
        'Football': {'Faible': 6, 'Modérée': 8, 'Élevée': 10, 'Très élevée': 12},
        'Basketball': {'Faible': 6, 'Modérée': 8, 'Élevée': 10, 'Très élevée': 12},
        'Tennis': {'Faible': 5, 'Modérée': 7, 'Élevée': 9, 'Très élevée': 11},
        'Randonnée': {'Faible': 5, 'Modérée': 7, 'Élevée': 9, 'Très élevée': 11},
        'Escalade': {'Faible': 6, 'Modérée': 8, 'Élevée': 10, 'Très élevée': 12},
        'Boxe': {'Faible': 7, 'Modérée': 9, 'Élevée': 11, 'Très élevée': 13},
        'Autre': {'Faible': 3, 'Modérée': 4, 'Élevée': 5, 'Très élevée': 6}
    }
    
    if type_activite not in met_par_activite:
        met = 4
    else:
        met = met_par_activite[type_activite].get(intensite, 4)
    
    calories_par_minute = met * (poids or 70) * 0.0175
    
    return calories_par_minute

def generer_planning_repas(utilisateur, preferences, objectif_calorique, duree_jours, objectif_type):
    """Génère un planning de repas personnalisé"""
    
    # Récupérer les préférences de l'utilisateur
    preferences_utilisateur = PreferenceAliment.query.filter_by(
        utilisateur_id=utilisateur.id
    ).all()
    
    aliments_exclus_ids = [p.idaliment for p in preferences_utilisateur if p.categorie == 'exclu']
    aliments_favoris_ids = [p.idaliment for p in preferences_utilisateur if p.categorie == 'favori']
    
    # Récupérer les aliments disponibles
    query = Aliment.query
    if aliments_exclus_ids:
        query = query.filter(~Aliment.idaliment.in_(aliments_exclus_ids))
    
    # Filtrer selon les préférences alimentaires
    if preferences == 'vegetarien':
        viandes_poissons = ['poulet', 'bœuf', 'porc', 'veau', 'agneau', 'jambon', 'saumon', 'thon', 'cabillaud', 'crevette', 'moule']
        for viande in viandes_poissons:
            query = query.filter(~Aliment.nom.ilike(f'%{viande}%'))
    elif preferences == 'sans_gluten':
        gluten_aliments = ['pain', 'pâtes', 'blé', 'farine', 'biscuit', 'gâteau']
        for gluten in gluten_aliments:
            query = query.filter(~Aliment.nom.ilike(f'%{gluten}%'))
    elif preferences == 'basses_calories':
        query = query.filter(Aliment.calories < 200)
    
    aliments_disponibles = query.all()
    
    # Organiser les aliments par catégories
    aliments_par_categorie = {
        'proteines': [],
        'glucides': [],
        'legumes': [],
        'fruits': [],
        'lipides': [],
        'laitiers': []
    }
    
    for aliment in aliments_disponibles:
        nom_lower = aliment.nom.lower()
        
        # Catégoriser les aliments
        if any(proteine in nom_lower for proteine in ['poulet', 'bœuf', 'porc', 'saumon', 'thon', 'crevette', 'œuf', 'lentille', 'pois chiche']):
            if aliment.proteines > 5:
                aliments_par_categorie['proteines'].append(aliment)
        elif any(glucide in nom_lower for glucide in ['riz', 'pâte', 'pain', 'avoine', 'quinoa', 'pomme de terre']):
            if aliment.glucides > 15:
                aliments_par_categorie['glucides'].append(aliment)
        elif any(legume in nom_lower for legume in ['carotte', 'brocoli', 'tomate', 'concombre', 'épinard', 'salade', 'chou', 'courgette', 'poivron', 'oignon']):
            aliments_par_categorie['legumes'].append(aliment)
        elif any(fruit in nom_lower for fruit in ['pomme', 'banane', 'orange', 'fraise', 'raisin', 'poire', 'pêche', 'kiwi', 'ananas']):
            aliments_par_categorie['fruits'].append(aliment)
        elif any(laitier in nom_lower for laitier in ['lait', 'yaourt', 'fromage', 'beurre']):
            aliments_par_categorie['laitiers'].append(aliment)
        elif any(lipide in nom_lower for lipide in ['huile', 'noix', 'amande', 'avocat', 'olive']):
            if aliment.lipides > 30:
                aliments_par_categorie['lipides'].append(aliment)
    
    # Ajuster l'objectif calorique selon le type d'objectif
    if objectif_type == 'perte':
        objectif_calorique *= 0.85  # Réduction de 15% pour la perte de poids
    elif objectif_type == 'prise':
        objectif_calorique *= 1.15  # Augmentation de 15% pour la prise de muscle
    
    # Répartition des calories par repas
    repartition_calories = {
        'Petit-déjeuner': 0.25,
        'Déjeuner': 0.35,
        'Dîner': 0.30,
        'Collation': 0.10
    }
    
    types_repas = ['Petit-déjeuner', 'Déjeuner', 'Dîner', 'Collation']
    planning_complet = []
    
    # Générer chaque jour
    for jour_num in range(1, duree_jours + 1):
        jour_planning = {
            'numero': jour_num,
            'repas': {},
            'total_calories': 0
        }
        
        # Générer chaque repas de la journée
        for type_repas in types_repas:
            calories_repas = objectif_calorique * repartition_calories[type_repas]
            
            # Générer le repas
            repas = generer_repas_unique(
                type_repas=type_repas,
                calories_cibles=calories_repas,
                aliments_par_categorie=aliments_par_categorie,
                aliments_favoris_ids=aliments_favoris_ids,
                jour_num=jour_num,
                objectif_type=objectif_type
            )
            
            jour_planning['repas'][type_repas] = repas
            jour_planning['total_calories'] += sum(item['calories'] for item in repas)
        
        planning_complet.append(jour_planning)
    
    return planning_complet

def generer_repas_unique(type_repas, calories_cibles, aliments_par_categorie, aliments_favoris_ids, jour_num, objectif_type):
    """Génère un repas unique avec variété"""
    
    repas = []
    calories_restantes = calories_cibles
    
    # Déterminer la composition du repas selon le type
    if type_repas == 'Petit-déjeuner':
        # Protéines + glucides + fruits
        categories = ['glucides', 'fruits', 'laitiers', 'proteines']
        proportions = [0.4, 0.3, 0.2, 0.1]
    elif type_repas == 'Déjeuner':
        # Protéines + glucides + légumes + lipides
        categories = ['proteines', 'glucides', 'legumes', 'lipides']
        proportions = [0.35, 0.35, 0.25, 0.05]
    elif type_repas == 'Dîner':
        # Protéines + légumes + lipides légers
        categories = ['proteines', 'legumes', 'lipides']
        proportions = [0.4, 0.5, 0.1]
    else:  # Collation
        # Fruits ou laitiers légers
        categories = ['fruits', 'laitiers']
        proportions = [0.7, 0.3]
    
    # Adapter les proportions selon l'objectif
    if objectif_type == 'perte':
        # Réduire les glucides, augmenter les protéines
        if 'glucides' in categories:
            idx = categories.index('glucides')
            proportions[idx] *= 0.7
        if 'proteines' in categories:
            idx = categories.index('proteines')
            proportions[idx] *= 1.3
    elif objectif_type == 'prise':
        # Augmenter les glucides et protéines
        if 'glucides' in categories:
            idx = categories.index('glucides')
            proportions[idx] *= 1.2
        if 'proteines' in categories:
            idx = categories.index('proteines')
            proportions[idx] *= 1.2
    
    # Normaliser les proportions
    total_proportions = sum(proportions)
    proportions = [p/total_proportions for p in proportions]
    
    # Sélectionner des aliments pour chaque catégorie
    for i, categorie in enumerate(categories):
        if calories_restantes <= 10:  # Marge d'erreur
            break
        
        aliments_categorie = aliments_par_categorie.get(categorie, [])
        if not aliments_categorie:
            continue
        
        # Calorie cible pour cette catégorie
        calories_categorie = calories_cibles * proportions[i]
        
        # Prioriser les aliments favoris
        aliments_favoris = [a for a in aliments_categorie if a.idaliment in aliments_favoris_ids]
        autres_aliments = [a for a in aliments_categorie if a.idaliment not in aliments_favoris_ids]
        
        # Mélanger les listes (favoris en premier)
        aliments_disponibles = aliments_favoris + autres_aliments
        
        # Sélectionner un aliment (avec variation selon le jour)
        if aliments_disponibles:
            idx = (jour_num + i) % len(aliments_disponibles)  # Varier selon le jour
            aliment = aliments_disponibles[idx]
            
            # Calculer la quantité appropriée
            calories_par_100g = aliment.calories
            quantite = (calories_categorie / calories_par_100g) * 100
            
            # Limiter les quantités raisonnables
            if type_repas == 'Collation':
                quantite = min(quantite, 150)
            elif categorie == 'lipides':
                quantite = min(quantite, 30)
            else:
                quantite = min(quantite, 300)
            
            calories_reelles = (aliment.calories * quantite) / 100
            
            if calories_reelles <= calories_restantes:
                repas.append({
                    'aliment': aliment,
                    'quantite': round(quantite, 1),
                    'calories': round(calories_reelles, 1),
                    'categorie': categorie
                })
                calories_restantes -= calories_reelles
    
    # Si on a encore des calories, ajouter un aliment léger
    if calories_restantes > 50 and type_repas != 'Collation':
        # Chercher un légume léger
        legumes = aliments_par_categorie.get('legumes', [])
        if legumes:
            for legume in legumes:
                if legume.calories < 50:  # Légume très léger
                    quantite = (calories_restantes / legume.calories) * 100
                    quantite = min(quantite, 200)
                    calories_legume = (legume.calories * quantite) / 100
                    
                    repas.append({
                        'aliment': legume,
                        'quantite': round(quantite, 1),
                        'calories': round(calories_legume, 1),
                        'categorie': 'legumes_supp'
                    })
                    break
    
    return repas

# Route pour la page d'inscription
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    form = InscriptionForm()
    if form.validate_on_submit():
        existing_user = Utilisateur.query.filter_by(email=form.email.data).first()
        if existing_user:
            flash('Cet email est déjà utilisé.', 'danger')
            return redirect(url_for('signup'))
        
        hashed_password = generate_password_hash(form.password.data)
        
        new_user = Utilisateur(
            nom=form.nom.data,
            prenom=form.prenom.data,
            email=form.email.data,
            password=hashed_password,
            profil_complet=False
        )
        
        db.session.add(new_user)
        db.session.commit()
        flash('Inscription réussie! Vous pouvez maintenant vous connecter.', 'success')
        return redirect(url_for('login'))
    
    return render_template('signup.html', form=form)

# Route pour la page de connexion
@app.route('/login', methods=['GET', 'POST'])
def login():
    form = ConnexionForm()
    if form.validate_on_submit():
        user = Utilisateur.query.filter_by(email=form.email.data).first()
        
        if user and check_password_hash(user.password, form.password.data):
            login_user(user)
            flash('Connexion réussie!', 'success')
            
            # Vérifier si le profil est complet
            if not user.profil_complet:
                return redirect(url_for('completer_profil'))
            else:
                return redirect(url_for('dashboard'))
        
        flash('Identifiants incorrects.', 'danger')
    
    return render_template('login.html', form=form)

# Route pour compléter le profil (première connexion)
@app.route('/completer-profil', methods=['GET', 'POST'])
@login_required
def completer_profil():
    # Si le profil est déjà complet, rediriger vers le dashboard
    if current_user.profil_complet:
        return redirect(url_for('dashboard'))
    
    form = ProfilForm()
    
    if form.validate_on_submit():
        try:
            # Mettre à jour les informations de l'utilisateur
            current_user.date_naissance = form.date_naissance.data
            current_user.sexe = form.sexe.data
            current_user.taille = form.taille.data
            current_user.poids_actuelle = form.poids_actuelle.data  # Gardé pour historique
            current_user.objectif_poids = form.objectif_poids.data
            current_user.niveau_activite = form.niveau_activite.data
            current_user.profil_complet = True
            
            # Ajouter un suivi de poids initial
            suivi_poids = SuiviPoids(
                date_suivi=date.today(),
                poids=form.poids_actuelle.data,
                utilisateur_id=current_user.id
            )
            db.session.add(suivi_poids)
            
            # Calculer et enregistrer l'objectif calorique
            objectif_calorique = calculer_objectif_calorique(current_user)
            if objectif_calorique:
                current_user.objectif_calorique = objectif_calorique
            
            db.session.commit()
            flash('Profil complété avec succès!', 'success')
            return redirect(url_for('dashboard'))
            
        except Exception as e:
            db.session.rollback()
            flash('Une erreur est survenue. Veuillez réessayer.', 'danger')
            print(f"Erreur lors de la mise à jour du profil: {e}")
    
    return render_template('completer_profil.html', form=form)

# Route pour consulter et modifier le profil
@app.route('/profil', methods=['GET', 'POST'])
@login_required
def profil():
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    # Initialiser les formulaires
    form = ModifierProfilForm()
    form_maj_poids = MettreAJourPoidsForm()
    
    # Récupérer le dernier poids pour l'affichage
    dernier_poids = obtenir_dernier_poids(current_user.id)
    if not dernier_poids:
        dernier_poids = current_user.poids_actuelle
    
    # Pré-remplir le formulaire avec les données actuelles (GET seulement)
    if request.method == 'GET':
        form.nom.data = current_user.nom
        form.prenom.data = current_user.prenom
        form.email.data = current_user.email
        form.date_naissance.data = current_user.date_naissance
        form.sexe.data = current_user.sexe
        form.taille.data = current_user.taille
        form.poids_actuelle.data = dernier_poids  # Afficher le dernier poids
        form.objectif_poids.data = current_user.objectif_poids
        form.niveau_activite.data = current_user.niveau_activite
    
    # DÉBUT - Traitement du formulaire de modification du profil
    if request.method == 'POST' and 'submit' in request.form:
        print("=== DÉBUT TRAITEMENT MODIFICATION PROFIL ===")
        print("Données reçues:", request.form)
        
        # Valider le formulaire
        if not form.validate():
            print("Erreurs de validation:", form.errors)
            flash('Veuillez corriger les erreurs dans le formulaire.', 'danger')
        else:
            try:
                # Vérifier si l'email a changé et s'il est déjà utilisé
                if form.email.data != current_user.email:
                    existing_user = Utilisateur.query.filter_by(email=form.email.data).first()
                    if existing_user and existing_user.id != current_user.id:
                        flash('Cet email est déjà utilisé par un autre compte.', 'danger')
                        return redirect(url_for('profil'))
                
                # Mettre à jour les informations de l'utilisateur (sauf le poids)
                current_user.nom = form.nom.data
                current_user.prenom = form.prenom.data
                current_user.email = form.email.data
                current_user.date_naissance = form.date_naissance.data
                current_user.sexe = form.sexe.data
                current_user.taille = form.taille.data
                current_user.objectif_poids = form.objectif_poids.data
                current_user.niveau_activite = form.niveau_activite.data
                
                # Ne pas mettre à jour poids_actuelle ici
                # Le poids est géré uniquement via le formulaire de mise à jour du poids
                
                # Recalculer l'objectif calorique
                objectif_calorique = calculer_objectif_calorique(current_user)
                if objectif_calorique:
                    current_user.objectif_calorique = objectif_calorique
                
                # Sauvegarder les changements
                db.session.commit()
                print("Profil mis à jour avec succès!")
                flash('Profil mis à jour avec succès!', 'success')
                
                # Rediriger pour éviter la soumission multiple
                return redirect(url_for('profil'))
                
            except Exception as e:
                db.session.rollback()
                error_msg = f'Erreur lors de la mise à jour: {str(e)}'
                print(error_msg)
                flash(error_msg, 'danger')
        print("=== FIN TRAITEMENT MODIFICATION PROFIL ===")
    
    # DÉBUT - Traitement du formulaire de mise à jour du poids uniquement
    elif request.method == 'POST' and 'submit_poids' in request.form:
        print("=== DÉBUT TRAITEMENT MAJ POIDS ===")
        if form_maj_poids.validate_on_submit():
            try:
                nouveau_poids = form_maj_poids.poids.data
                date_suivi = form_maj_poids.date_suivi.data
                
                # Vérifier si le poids a changé de manière significative
                if abs(nouveau_poids - dernier_poids) >= 0.1:
                    # Ajouter un suivi de poids
                    suivi_poids = SuiviPoids(
                        date_suivi=date_suivi,
                        poids=nouveau_poids,
                        utilisateur_id=current_user.id
                    )
                    db.session.add(suivi_poids)
                    
                    # Mettre à jour poids_actuelle pour garder une trace
                    # mais ce n'est plus utilisé comme source principale
                    current_user.poids_actuelle = nouveau_poids
                    
                    # Recalculer l'objectif calorique
                    objectif_calorique = calculer_objectif_calorique(current_user)
                    if objectif_calorique:
                        current_user.objectif_calorique = objectif_calorique
                    
                    db.session.commit()
                    flash(f'Poids mis à jour: {nouveau_poids} kg (ajouté à l\'historique)', 'success')
                else:
                    flash('Le nouveau poids est identique ou trop proche du poids actuel.', 'info')
                
                return redirect(url_for('profil'))
                
            except Exception as e:
                db.session.rollback()
                flash(f'Erreur lors de la mise à jour du poids: {str(e)}', 'danger')
        else:
            print("Erreurs de validation poids:", form_maj_poids.errors)
            flash('Veuillez corriger les erreurs dans le formulaire de poids.', 'danger')
        print("=== FIN TRAITEMENT MAJ POIDS ===")
    
    # Récupérer l'historique des poids
    historique_poids = SuiviPoids.query.filter_by(utilisateur_id=current_user.id)\
                                      .order_by(SuiviPoids.date_suivi.desc())\
                                      .limit(20)\
                                      .all()
    
    # Calculer l'âge
    age = calculer_age(current_user.date_naissance) if current_user.date_naissance else None
    
    # Calculer l'IMC avec le dernier poids
    imc = None
    if current_user.taille and dernier_poids:
        taille_m = current_user.taille / 100
        imc = dernier_poids / (taille_m * taille_m)
    
    return render_template('profil.html',
                         form=form,
                         form_maj_poids=form_maj_poids,
                         user=current_user,
                         age=age,
                         imc=imc,
                         historique_poids=historique_poids,
                         stats_poids={},
                         dernier_poids=dernier_poids)

@app.route('/statistiques')
@login_required
def statistiques():
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    # Récupérer le dernier poids
    dernier_poids = obtenir_dernier_poids(current_user.id)
    if not dernier_poids:
        dernier_poids = current_user.poids_actuelle
    
    # Récupérer les données de poids sur les 30 derniers jours
    date_limite = date.today() - timedelta(days=30)
    suivis_poids = SuiviPoids.query.filter_by(utilisateur_id=current_user.id)\
                                  .filter(SuiviPoids.date_suivi >= date_limite)\
                                  .order_by(SuiviPoids.date_suivi)\
                                  .all()
    
    # Préparer les données pour le graphique de poids
    poids_data = []
    poids_dates = []
    for suivi in suivis_poids:
        poids_data.append(float(suivi.poids))
        poids_dates.append(suivi.date_suivi.strftime('%d/%m'))
    
    # Récupérer les calories des 7 derniers jours
    date_7jours = date.today() - timedelta(days=7)
    calories_consommees = []
    calories_brulees = []
    calories_dates = []
    # Utiliser l'objectif calorique stocké
    objectif_calorique = current_user.objectif_calorique
    if not objectif_calorique:
        objectif_calorique = calculer_objectif_calorique(current_user)
    objectifs_caloriques = []
    
    for i in range(7):
        jour = date.today() - timedelta(days=6-i)
        calories_dates.append(jour.strftime('%d/%m'))
        
        # Calories consommées ce jour
        repas_du_jour = Repas.query.filter_by(utilisateur_id=current_user.id)\
                                  .filter(db.func.date(Repas.date_repas) == jour)\
                                  .all()
        calories_jour = sum(repas.total_calories or 0 for repas in repas_du_jour)
        calories_consommees.append(float(calories_jour))
        
        # Calories brûlées ce jour
        activites_du_jour = ActivitePhysique.query.filter_by(utilisateur_id=current_user.id)\
                                                 .filter(db.func.date(ActivitePhysique.date_activite) == jour)\
                                                 .all()
        calories_activites = sum(activite.calories_brulees for activite in activites_du_jour)
        calories_brulees.append(float(calories_activites))
        
        # Objectif calorique pour ce jour
        objectifs_caloriques.append(float(objectif_calorique) if objectif_calorique else 0)
    
    # Calculer le solde calorique quotidien
    soldes_caloriques = []
    for i in range(len(calories_consommees)):
        solde = calories_consommees[i] - objectifs_caloriques[i] - calories_brulees[i]
        soldes_caloriques.append(float(solde))
    
    # Statistiques mensuelles
    aujourdhui = date.today()
    premier_jour_mois = date(aujourdhui.year, aujourdhui.month, 1)
    
    # Calories du mois
    calories_mois = db.session.query(func.sum(Repas.total_calories))\
                              .filter(Repas.utilisateur_id == current_user.id)\
                              .filter(Repas.date_repas >= premier_jour_mois)\
                              .scalar() or 0
    
    # Activités du mois
    calories_activites_mois = db.session.query(func.sum(ActivitePhysique.calories_brulees))\
                                       .filter(ActivitePhysique.utilisateur_id == current_user.id)\
                                       .filter(ActivitePhysique.date_activite >= premier_jour_mois)\
                                       .scalar() or 0
    
    # Nombre de repas du mois
    nb_repas_mois = db.session.query(func.count(Repas.idrepas))\
                              .filter(Repas.utilisateur_id == current_user.id)\
                              .filter(Repas.date_repas >= premier_jour_mois)\
                              .scalar() or 0
    
    # Variation de poids ce mois-ci
    variation_poids_mois = 0
    abs_variation_poids_mois = 0
    
    # Récupérer le premier poids du mois
    poids_debut_mois = db.session.query(SuiviPoids.poids)\
                                 .filter(SuiviPoids.utilisateur_id == current_user.id)\
                                 .filter(SuiviPoids.date_suivi >= premier_jour_mois)\
                                 .order_by(SuiviPoids.date_suivi)\
                                 .first()
    
    if poids_debut_mois and dernier_poids:
        variation_poids_mois = dernier_poids - poids_debut_mois[0]
        abs_variation_poids_mois = abs(variation_poids_mois)
    
    # Données pour graphiques circulaires (macronutriments)
    # Récupérer les repas des 7 derniers jours
    date_limite_macros = date.today() - timedelta(days=7)
    
    # Requête pour obtenir les totaux de macronutriments
    result = db.session.query(
        func.sum(Aliment.proteines * RepasAliment.quantite / 100).label('total_proteines'),
        func.sum(Aliment.glucides * RepasAliment.quantite / 100).label('total_glucides'),
        func.sum(Aliment.lipides * RepasAliment.quantite / 100).label('total_lipides')
    ).join(RepasAliment, Aliment.idaliment == RepasAliment.idaliment)\
     .join(Repas, RepasAliment.idrepas == Repas.idrepas)\
     .filter(Repas.utilisateur_id == current_user.id)\
     .filter(Repas.date_repas >= date_limite_macros)\
     .first()
    
    macros_data = {
        'proteines': float(result.total_proteines or 0),
        'glucides': float(result.total_glucides or 0),
        'lipides': float(result.total_lipides or 0)
    }
    
    # Convertir en pourcentages
    total_macros = sum(macros_data.values())
    if total_macros > 0:
        macros_pourcentages = {
            'proteines': round((macros_data['proteines'] / total_macros * 100), 1),
            'glucides': round((macros_data['glucides'] / total_macros * 100), 1),
            'lipides': round((macros_data['lipides'] / total_macros * 100), 1)
        }
    else:
        macros_pourcentages = {'proteines': 0.0, 'glucides': 0.0, 'lipides': 0.0}
    
    # Calculer le reste à perdre/prendre
    reste_poids = 0
    if dernier_poids and current_user.objectif_poids:
        reste_poids = dernier_poids - current_user.objectif_poids
    
    # Calculer le pourcentage de progression
    progression_pourcentage = 0
    if dernier_poids and current_user.objectif_poids:
        if dernier_poids > current_user.objectif_poids:
            # Cas perte de poids
            poids_depart = max(dernier_poids, dernier_poids + 5)
            poids_a_perdre = poids_depart - current_user.objectif_poids
            poids_perdu = poids_depart - dernier_poids
            
            if poids_a_perdre > 0:
                progression_pourcentage = min(100, max(0, (poids_perdu / poids_a_perdre) * 100))
            else:
                progression_pourcentage = 100
        else:
            progression_pourcentage = 0
    
    return render_template('statistiques.html',
                         user=current_user,
                         poids_data=json.dumps(poids_data),
                         poids_dates=json.dumps(poids_dates),
                         calories_consommees=json.dumps(calories_consommees),
                         calories_brulees=json.dumps(calories_brulees),
                         calories_dates=json.dumps(calories_dates),
                         objectifs_caloriques=json.dumps(objectifs_caloriques),
                         soldes_caloriques=json.dumps(soldes_caloriques),
                         objectif_calorique=objectif_calorique,
                         macros_pourcentages=macros_pourcentages,
                         calories_mois=calories_mois,
                         calories_activites_mois=calories_activites_mois,
                         nb_repas_mois=nb_repas_mois,
                         variation_poids_mois=variation_poids_mois,
                         abs_variation_poids_mois=abs_variation_poids_mois,
                         reste_poids=reste_poids,
                         progression_pourcentage=progression_pourcentage,
                         poids_actuelle=dernier_poids,
                         objectif_poids=current_user.objectif_poids)

# Route pour ajouter un repas
@app.route('/ajouter-repas', methods=['GET', 'POST'])
@login_required
def ajouter_repas():
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    form = RepasForm()
    
    # Récupérer les préférences pour filtrer les aliments
    preferences = PreferenceAliment.query.filter_by(utilisateur_id=current_user.id).all()
    aliments_exclus_ids = [p.idaliment for p in preferences if p.categorie == 'exclu']
    
    # Récupérer les aliments populaires non exclus
    query = Aliment.query
    if aliments_exclus_ids:
        query = query.filter(~Aliment.idaliment.in_(aliments_exclus_ids))
    
    aliments_populaires = query.limit(20).all()
    
    if request.method == 'POST' and form.validate():
        try:
            # Récupérer les aliments du formulaire
            aliments_data = request.form.getlist('aliment_id[]')
            quantites_data = request.form.getlist('quantite[]')
            
            if not aliments_data or not quantites_data:
                flash('Veuillez ajouter au moins un aliment.', 'danger')
                return redirect(url_for('ajouter_repas'))
            
            # Créer un nouveau repas
            date_repas_complete = datetime.combine(form.date_repas.data, datetime.now().time())
            
            nouveau_repas = Repas(
                type_repas=form.type_repas.data,
                date_repas=date_repas_complete,
                total_calories=0,
                utilisateur_id=current_user.id
            )
            
            db.session.add(nouveau_repas)
            db.session.flush()
            
            total_calories = 0
            aliments_ajoutes = []
            
            # Ajouter chaque aliment au repas
            for i in range(len(aliments_data)):
                if aliments_data[i] and quantites_data[i]:
                    aliment = Aliment.query.get(aliments_data[i])
                    quantite = float(quantites_data[i])
                    
                    if aliment and quantite > 0:
                        # Ajouter l'aliment au repas
                        repas_aliment = RepasAliment(
                            idrepas=nouveau_repas.idrepas,
                            idaliment=aliment.idaliment,
                            quantite=quantite
                        )
                        db.session.add(repas_aliment)
                        
                        # Calculer les calories
                        calories_aliment = (aliment.calories * quantite) / 100
                        total_calories += calories_aliment
                        aliments_ajoutes.append(f"{quantite}g de {aliment.nom}")
            
            # Mettre à jour le total de calories du repas
            nouveau_repas.total_calories = total_calories
            
            db.session.commit()
            
            if aliments_ajoutes:
                flash(f'Repas "{form.type_repas.data}" ajouté avec succès!', 'success')
            else:
                flash('Aucun aliment valide ajouté au repas.', 'warning')
                
            return redirect(url_for('historique_repas'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Une erreur est survenue: {str(e)}', 'danger')
            print(f"Erreur: {e}")
    
    return render_template('ajouter_repas.html', 
                         form=form, 
                         aliments_populaires=aliments_populaires)

# Route pour rechercher des aliments (AJAX)
@app.route('/rechercher-aliments', methods=['GET'])
@login_required
def rechercher_aliments():
    terme = request.args.get('q', '').lower()
    if terme:
        aliments = Aliment.query.filter(Aliment.nom.ilike(f'%{terme}%')).limit(10).all()
        result = [{'id': a.idaliment, 
                  'nom': a.nom, 
                  'calories': a.calories,
                  'proteines': a.proteines,
                  'glucides': a.glucides,
                  'lipides': a.lipides} 
                 for a in aliments]
        return jsonify(result)
    return jsonify([])

# Route pour gérer les préférences alimentaires
@app.route('/preferences-alimentaires', methods=['GET', 'POST'])
@login_required
def preferences_alimentaires():
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    # Récupérer les préférences existantes
    preferences = PreferenceAliment.query.filter_by(utilisateur_id=current_user.id).all()
    
    # Organiser les préférences par catégorie
    aliments_favoris = []
    aliments_exclus = []
    
    for pref in preferences:
        aliment_info = {
            'id': pref.aliment.idaliment,
            'nom': pref.aliment.nom,
            'calories': pref.aliment.calories,
            'proteines': pref.aliment.proteines,
            'glucides': pref.aliment.glucides,
            'lipides': pref.aliment.lipides
        }
        if pref.categorie == 'favori':
            aliments_favoris.append(aliment_info)
        else:
            aliments_exclus.append(aliment_info)
    
    # Gérer l'ajout de nouvelles préférences
    if request.method == 'POST':
        action = request.form.get('action')
        aliment_id = request.form.get('aliment_id')
        categorie = request.form.get('categorie')
        
        if action == 'ajouter' and aliment_id and categorie:
            try:
                # Vérifier si la préférence existe déjà
                existing = PreferenceAliment.query.filter_by(
                    utilisateur_id=current_user.id,
                    idaliment=aliment_id
                ).first()
                
                if existing:
                    # Mettre à jour la catégorie
                    existing.categorie = categorie
                    flash(f'Préférence mise à jour pour {categorie}', 'info')
                else:
                    # Créer une nouvelle préférence
                    nouvelle_preference = PreferenceAliment(
                        utilisateur_id=current_user.id,
                        idaliment=aliment_id,
                        categorie=categorie
                    )
                    db.session.add(nouvelle_preference)
                    aliment = Aliment.query.get(aliment_id)
                    flash(f'{aliment.nom} ajouté aux {categorie}s', 'success')
                
                db.session.commit()
                
            except Exception as e:
                db.session.rollback()
                flash(f'Erreur: {str(e)}', 'danger')
        
        elif action == 'supprimer':
            preference_id = request.form.get('preference_id')
            if preference_id:
                try:
                    preference = PreferenceAliment.query.get(preference_id)
                    if preference and preference.utilisateur_id == current_user.id:
                        db.session.delete(preference)
                        db.session.commit()
                        flash('Préférence supprimée', 'success')
                except Exception as e:
                    db.session.rollback()
                    flash(f'Erreur: {str(e)}', 'danger')
        
        return redirect(url_for('preferences_alimentaires'))
    
    return render_template('preferences_alimentaires.html',
                         aliments_favoris=aliments_favoris,
                         aliments_exclus=aliments_exclus)

# Route pour rechercher des aliments avec filtrage par préférences
@app.route('/rechercher-aliments-filtres', methods=['GET'])
@login_required
def rechercher_aliments_filtres():
    terme = request.args.get('q', '').lower()
    filtre_preferences = request.args.get('filtre', 'tous')
    
    # Récupérer les préférences de l'utilisateur
    preferences = PreferenceAliment.query.filter_by(utilisateur_id=current_user.id).all()
    aliments_exclus_ids = [p.idaliment for p in preferences if p.categorie == 'exclu']
    aliments_favoris_ids = [p.idaliment for p in preferences if p.categorie == 'favori']
    
    # Base de requête
    query = Aliment.query
    
    # Appliquer le terme de recherche
    if terme:
        query = query.filter(Aliment.nom.ilike(f'%{terme}%'))
    
    # Appliquer le filtre des préférences
    if filtre_preferences == 'favoris':
        if aliments_favoris_ids:
            query = query.filter(Aliment.idaliment.in_(aliments_favoris_ids))
        else:
            return jsonify([])
    elif filtre_preferences == 'exclus':
        if aliments_exclus_ids:
            query = query.filter(Aliment.idaliment.in_(aliments_exclus_ids))
        else:
            return jsonify([])
    elif filtre_preferences == 'non_exclus':
        if aliments_exclus_ids:
            query = query.filter(~Aliment.idaliment.in_(aliments_exclus_ids))
    
    aliments = query.limit(20).all()
    
    result = []
    for a in aliments:
        aliment_info = {
            'id': a.idaliment,
            'nom': a.nom,
            'calories': a.calories,
            'proteines': a.proteines,
            'glucides': a.glucides,
            'lipides': a.lipides,
            'est_favori': a.idaliment in aliments_favoris_ids,
            'est_exclu': a.idaliment in aliments_exclus_ids
        }
        result.append(aliment_info)
    
    return jsonify(result)

# Route pour l'historique des repas
@app.route('/historique-repas')
@login_required
def historique_repas():
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    # Récupérer les repas de l'utilisateur
    repas = Repas.query.filter_by(utilisateur_id=current_user.id)\
                      .order_by(Repas.date_repas.desc())\
                      .all()
    
    # Préparer les données pour l'affichage
    repas_details = []
    for repas_item in repas:
        aliments = []
        total_calories = 0
        total_proteines = 0
        total_glucides = 0
        total_lipides = 0
        
        for assoc in repas_item.aliments_associes:
            aliment = assoc.aliment
            quantite = assoc.quantite
            
            calories = (aliment.calories * quantite) / 100
            proteines = (aliment.proteines * quantite) / 100
            glucides = (aliment.glucides * quantite) / 100
            lipides = (aliment.lipides * quantite) / 100
            
            aliments.append({
                'nom': aliment.nom,
                'quantite': quantite,
                'calories': calories,
                'proteines': proteines,
                'glucides': glucides,
                'lipides': lipides
            })
            
            total_calories += calories
            total_proteines += proteines
            total_glucides += glucides
            total_lipides += lipides
        
        repas_details.append({
            'repas': repas_item,
            'aliments': aliments,
            'total_calories': total_calories,
            'total_proteines': total_proteines,
            'total_glucides': total_glucides,
            'total_lipides': total_lipides
        })
    
    return render_template('historique_repas.html',
                         repas_details=repas_details)

# Route pour ajouter une activité physique
@app.route('/ajouter-activite', methods=['GET', 'POST'])
@login_required
def ajouter_activite():
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    form = ActiviteForm()
    dernier_poids = obtenir_dernier_poids(current_user.id)
    
    if request.method == 'POST' and form.validate():
        try:
            # Vérifier que l'utilisateur a un poids
            if not dernier_poids:
                flash('Veuillez d\'abord enregistrer votre poids actuel.', 'warning')
                return redirect(url_for('profil'))
            
            # Calculer les calories brûlées avec le dernier poids
            calories_par_minute = calculer_calories_activite(
                form.type_activite.data, 
                form.intensite.data,
                dernier_poids
            )
            
            calories_brulees = calories_par_minute * form.duree.data
            
            # Créer la date complète avec l'heure actuelle
            date_activite_complete = datetime.combine(form.date_activite.data, datetime.now().time())
            
            nouvelle_activite = ActivitePhysique(
                type=form.type_activite.data,
                duree=form.duree.data,
                calories_brulees=calories_brulees,
                date_activite=date_activite_complete,
                utilisateur_id=current_user.id
            )
            
            db.session.add(nouvelle_activite)
            db.session.commit()
            
            flash(f'Activité "{form.type_activite.data}" enregistrée! {calories_brulees:.0f} calories brûlées.', 'success')
            return redirect(url_for('historique_activites'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Une erreur est survenue: {str(e)}', 'danger')
            print(f"Erreur ajouter_activite: {e}")
    
    return render_template('ajouter_activite.html', form=form)

# Route pour l'historique des activités
@app.route('/historique-activites')
@login_required
def historique_activites():
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    # Récupérer les activités de l'utilisateur
    activites = ActivitePhysique.query.filter_by(utilisateur_id=current_user.id)\
                                     .order_by(ActivitePhysique.date_activite.desc())\
                                     .all()
    
    # Calculer les statistiques
    total_calories = 0
    total_minutes = 0
    activites_par_type = {}
    
    # Statistiques du mois en cours
    mois_courant = datetime.now().month
    calories_mois = 0
    activites_mois = 0
    minutes_mois = 0
    
    if activites:
        total_calories = sum(a.calories_brulees for a in activites)
        total_minutes = sum(a.duree for a in activites)
        
        for activite in activites:
            if activite.type not in activites_par_type:
                activites_par_type[activite.type] = {
                    'count': 0,
                    'total_calories': 0,
                    'total_minutes': 0
                }
            activites_par_type[activite.type]['count'] += 1
            activites_par_type[activite.type]['total_calories'] += activite.calories_brulees
            activites_par_type[activite.type]['total_minutes'] += activite.duree
            
            # Statistiques du mois
            if activite.date_activite.month == mois_courant:
                calories_mois += activite.calories_brulees
                activites_mois += 1
                minutes_mois += activite.duree
    
    return render_template('historique_activites.html',
                         activites=activites,
                         total_calories=total_calories,
                         total_minutes=total_minutes,
                         activites_par_type=activites_par_type,
                         calories_mois=calories_mois,
                         activites_mois=activites_mois,
                         minutes_mois=minutes_mois)

# Routes pour le planning
@app.route('/generer-planning', methods=['GET', 'POST'])
@login_required
def generer_planning():
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    form = GenererPlanningForm()
    
    if form.validate_on_submit():
        try:
            # Récupérer l'objectif calorique
            objectif_calorique = current_user.objectif_calorique
            if not objectif_calorique:
                objectif_calorique = calculer_objectif_calorique(current_user)
                if objectif_calorique:
                    current_user.objectif_calorique = objectif_calorique
                    db.session.commit()
            
            # Calculer la date de fin
            duree = int(form.duree.data)
            date_fin = form.date_debut.data + timedelta(days=duree-1)
            
            # Générer le planning
            planning_data = generer_planning_repas(
                utilisateur=current_user,
                preferences=form.preferences.data,
                objectif_calorique=objectif_calorique,
                duree_jours=duree,
                objectif_type=form.objectif.data
            )
            
            # Sauvegarder le planning dans la base de données
            nouveau_planning = PlanningRepas(
                utilisateur_id=current_user.id,
                nom=form.nom.data,
                date_debut=form.date_debut.data,
                date_fin=date_fin,
                calories_journalieres=objectif_calorique,
                date_creation=datetime.now()
            )
            
            db.session.add(nouveau_planning)
            db.session.flush()
            
            # Sauvegarder chaque jour
            for jour_num, jour_data in enumerate(planning_data, 1):
                jour_planning = JourPlanning(
                    planning_id=nouveau_planning.idplanning,
                    numero_jour=jour_num,
                    total_calories=jour_data['total_calories']
                )
                db.session.add(jour_planning)
                db.session.flush()
                
                # Sauvegarder chaque repas
                ordre_repas = 1
                for type_repas, aliments in jour_data['repas'].items():
                    total_calories_repas = sum(item['calories'] for item in aliments)
                    
                    repas_planning = RepasPlanning(
                        jour_id=jour_planning.idjour,
                        type_repas=type_repas,
                        ordre=ordre_repas,
                        total_calories=total_calories_repas
                    )
                    db.session.add(repas_planning)
                    db.session.flush()
                    
                    # Sauvegarder chaque aliment
                    for aliment_data in aliments:
                        aliment_plan = AlimentPlanning(
                            repas_planning_id=repas_planning.idrepas_planning,
                            aliment_id=aliment_data['aliment'].idaliment,
                            quantite=aliment_data['quantite'],
                            calories=aliment_data['calories']
                        )
                        db.session.add(aliment_plan)
                    
                    ordre_repas += 1
            
            db.session.commit()
            flash(f'Planning "{form.nom.data}" généré avec succès!', 'success')
            return redirect(url_for('mes_plannings'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Erreur lors de la génération du planning: {str(e)}', 'danger')
    
    return render_template('generer_planning.html', form=form, user=current_user)

@app.route('/mes-plannings')
@login_required
def mes_plannings():
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    # Récupérer tous les plannings de l'utilisateur
    plannings = PlanningRepas.query.filter_by(utilisateur_id=current_user.id)\
                                  .order_by(PlanningRepas.date_creation.desc())\
                                  .all()
    
    return render_template('mes_plannings.html', plannings=plannings, user=current_user)

@app.route('/planning/<int:planning_id>')
@login_required
def voir_planning(planning_id):
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    planning = PlanningRepas.query.get_or_404(planning_id)
    
    if planning.utilisateur_id != current_user.id:
        flash('Accès non autorisé.', 'danger')
        return redirect(url_for('mes_plannings'))
    
    # Récupérer les jours avec leurs repas
    jours = JourPlanning.query.filter_by(planning_id=planning_id)\
                             .order_by(JourPlanning.numero_jour)\
                             .all()
    
    planning_details = []
    repas_planning_objects = {}  # Dictionnaire pour stocker les objets RepasPlanning
    
    for jour in jours:
        repas_list = []
        repas_jour = RepasPlanning.query.filter_by(jour_id=jour.idjour)\
                                       .order_by(RepasPlanning.ordre)\
                                       .all()
        
        # Stocker les objets RepasPlanning pour ce jour
        repas_planning_objects[jour.numero_jour] = repas_jour
        
        for repas in repas_jour:
            aliments_list = []
            aliments = AlimentPlanning.query.filter_by(repas_planning_id=repas.idrepas_planning).all()
            
            for aliment_plan in aliments:
                aliment = Aliment.query.get(aliment_plan.aliment_id)
                aliment_info = {
                    'aliment': aliment,
                    'quantite': aliment_plan.quantite,
                    'calories': aliment_plan.calories
                }
                aliments_list.append(aliment_info)
            
            repas_info = {
                'type': repas.type_repas,
                'total_calories': repas.total_calories,
                'aliments': aliments_list
            }
            repas_list.append(repas_info)
        
        jour_info = {
            'numero': jour.numero_jour,
            'total_calories': jour.total_calories,
            'repas': repas_list
        }
        planning_details.append(jour_info)
    
    return render_template('voir_planning.html', 
                         planning=planning, 
                         planning_details=planning_details,
                         repas_planning_objects=repas_planning_objects,  # Passer les objets au template
                         user=current_user,
                         timedelta=timedelta)

@app.route('/planning/<int:planning_id>/appliquer-jour', methods=['POST'])
@login_required
def appliquer_planning_jour(planning_id):
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    planning = PlanningRepas.query.get_or_404(planning_id)
    
    if planning.utilisateur_id != current_user.id:
        flash('Accès non autorisé.', 'danger')
        return redirect(url_for('mes_plannings'))
    
    jour_num = request.form.get('jour_num', type=int)
    
    if not jour_num or jour_num < 1:
        flash('Jour invalide.', 'danger')
        return redirect(url_for('voir_planning', planning_id=planning_id))
    
    jour = JourPlanning.query.filter_by(planning_id=planning_id, numero_jour=jour_num).first()
    
    if not jour:
        flash('Jour non trouvé.', 'danger')
        return redirect(url_for('voir_planning', planning_id=planning_id))
    
    try:
        date_aujourdhui = datetime.now()
        
        for repas_plan in jour.repas:
            nouveau_repas = Repas(
                type_repas=repas_plan.type_repas,
                date_repas=date_aujourdhui,
                total_calories=repas_plan.total_calories,
                utilisateur_id=current_user.id
            )
            
            db.session.add(nouveau_repas)
            db.session.flush()
            
            for aliment_plan in repas_plan.aliments:
                repas_aliment = RepasAliment(
                    idrepas=nouveau_repas.idrepas,
                    idaliment=aliment_plan.aliment_id,
                    quantite=aliment_plan.quantite
                )
                db.session.add(repas_aliment)
        
        db.session.commit()
        flash(f'Repas du jour {jour_num} appliqués avec succès!', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'application du planning: {str(e)}', 'danger')
    
    return redirect(url_for('voir_planning', planning_id=planning_id))

@app.route('/planning/<int:planning_id>/appliquer-repas', methods=['POST'])
@login_required
def appliquer_planning_repas(planning_id):
    """Applique un seul repas spécifique du planning"""
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    planning = PlanningRepas.query.get_or_404(planning_id)
    
    if planning.utilisateur_id != current_user.id:
        flash('Accès non autorisé.', 'danger')
        return redirect(url_for('mes_plannings'))
    
    jour_num = request.form.get('jour_num', type=int)
    repas_index = request.form.get('repas_index', type=int)
    
    if not jour_num or jour_num < 1 or repas_index is None:
        flash('Données invalides.', 'danger')
        return redirect(url_for('voir_planning', planning_id=planning_id))
    
    jour = JourPlanning.query.filter_by(planning_id=planning_id, numero_jour=jour_num).first()
    
    if not jour:
        flash('Jour non trouvé.', 'danger')
        return redirect(url_for('voir_planning', planning_id=planning_id))
    
    # Récupérer le repas spécifique
    repas_plan = RepasPlanning.query.filter_by(jour_id=jour.idjour)\
                                   .order_by(RepasPlanning.ordre)\
                                   .offset(repas_index)\
                                   .first()
    
    if not repas_plan:
        flash('Repas non trouvé.', 'danger')
        return redirect(url_for('voir_planning', planning_id=planning_id))
    
    try:
        date_aujourdhui = datetime.now()
        
        nouveau_repas = Repas(
            type_repas=repas_plan.type_repas,
            date_repas=date_aujourdhui,
            total_calories=repas_plan.total_calories,
            utilisateur_id=current_user.id
        )
        
        db.session.add(nouveau_repas)
        db.session.flush()
        
        for aliment_plan in repas_plan.aliments:
            repas_aliment = RepasAliment(
                idrepas=nouveau_repas.idrepas,
                idaliment=aliment_plan.aliment_id,
                quantite=aliment_plan.quantite
            )
            db.session.add(repas_aliment)
        
        db.session.commit()
        flash(f'Repas "{repas_plan.type_repas}" appliqué avec succès!', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'application du repas: {str(e)}', 'danger')
    
    return redirect(url_for('voir_planning', planning_id=planning_id))

@app.route('/planning/<int:planning_id>/repas-details', methods=['GET'])
@login_required
def get_repas_details(planning_id):
    """Retourne les détails d'un repas spécifique pour affichage dans le modal"""
    jour_num = request.args.get('jour', type=int)
    repas_index = request.args.get('index', type=int)
    
    planning = PlanningRepas.query.get_or_404(planning_id)
    if planning.utilisateur_id != current_user.id:
        return jsonify({'error': 'Accès non autorisé'}), 403
    
    jour = JourPlanning.query.filter_by(planning_id=planning_id, numero_jour=jour_num).first()
    if not jour:
        return jsonify({'error': 'Jour non trouvé'}), 404
    
    repas_plan = RepasPlanning.query.filter_by(jour_id=jour.idjour)\
                                   .order_by(RepasPlanning.ordre)\
                                   .offset(repas_index)\
                                   .first()
    
    if not repas_plan:
        return jsonify({'error': 'Repas non trouvé'}), 404
    
    aliments = []
    for aliment_plan in repas_plan.aliments:
        aliment = Aliment.query.get(aliment_plan.aliment_id)
        aliments.append({
            'nom': aliment.nom,
            'quantite': aliment_plan.quantite,
            'calories': aliment_plan.calories
        })
    
    return jsonify({
        'type_repas': repas_plan.type_repas,
        'total_calories': repas_plan.total_calories,
        'aliments': aliments
    })

@app.route('/planning/<int:planning_id>/supprimer', methods=['POST'])
@login_required
def supprimer_planning(planning_id):
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    planning = PlanningRepas.query.get_or_404(planning_id)
    
    if planning.utilisateur_id != current_user.id:
        flash('Accès non autorisé.', 'danger')
        return redirect(url_for('mes_plannings'))
    
    try:
        db.session.delete(planning)
        db.session.commit()
        flash('Planning supprimé avec succès!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la suppression: {str(e)}', 'danger')
    
    return redirect(url_for('mes_plannings'))

@app.route('/planning/<int:planning_id>/modifier-repas/<int:repas_planning_id>', methods=['GET', 'POST'])
@login_required
def modifier_repas_planning(planning_id, repas_planning_id):
    """Modifier un repas spécifique dans un planning"""
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    planning = PlanningRepas.query.get_or_404(planning_id)
    
    if planning.utilisateur_id != current_user.id:
        flash('Accès non autorisé.', 'danger')
        return redirect(url_for('mes_plannings'))
    
    repas_planning = RepasPlanning.query.get_or_404(repas_planning_id)
    
    # Vérifier que le repas appartient bien au planning
    jour = JourPlanning.query.get(repas_planning.jour_id)
    if jour.planning_id != planning_id:
        flash('Accès non autorisé.', 'danger')
        return redirect(url_for('voir_planning', planning_id=planning_id))
    
    # Récupérer les aliments du repas
    aliments_repas = AlimentPlanning.query.filter_by(repas_planning_id=repas_planning_id).all()
    
    # Récupérer les aliments disponibles pour la recherche
    aliments_disponibles = Aliment.query.limit(50).all()
    
    if request.method == 'POST':
        try:
            # Récupérer les données du formulaire
            aliments_ids = request.form.getlist('aliment_id[]')
            quantites = request.form.getlist('quantite[]')
            supprimer_ids = request.form.getlist('supprimer_id[]')
            
            # Supprimer les aliments marqués pour suppression
            if supprimer_ids:
                for aliment_planning_id in supprimer_ids:
                    if aliment_planning_id:
                        aliment_suppr = AlimentPlanning.query.get(aliment_planning_id)
                        if aliment_suppr and aliment_suppr.repas_planning_id == repas_planning_id:
                            db.session.delete(aliment_suppr)
            
            # Mettre à jour ou ajouter les aliments
            total_calories = 0
            
            # Créer un dictionnaire pour stocker les IDs des aliments existants
            aliments_existants = {}
            for i in range(len(aliments_ids)):
                # Récupérer l'ID de l'aliment planning depuis les champs du formulaire
                aliment_planning_id = request.form.get(f'aliment_planning_id_{i}')
                
                if aliment_planning_id and aliment_planning_id != 'new' and aliment_planning_id != 'None':
                    aliments_existants[i] = int(aliment_planning_id)
            
            # Traiter chaque aliment
            for i in range(len(aliments_ids)):
                if aliments_ids[i] and quantites[i]:
                    aliment_id = int(aliments_ids[i])
                    quantite = float(quantites[i])
                    
                    # Vérifier si c'est un aliment existant dans ce repas
                    aliment_planning_id = request.form.get(f'aliment_planning_id_{i}')
                    
                    if aliment_planning_id and aliment_planning_id != 'new' and aliment_planning_id != 'None':
                        # Mettre à jour un aliment existant
                        aliment_planning = AlimentPlanning.query.get(int(aliment_planning_id))
                        if aliment_planning and aliment_planning.repas_planning_id == repas_planning_id:
                            # Vérifier si l'aliment a changé
                            if aliment_planning.aliment_id != aliment_id:
                                # Créer un nouvel aliment et supprimer l'ancien
                                aliment = Aliment.query.get(aliment_id)
                                if aliment:
                                    nouveau_aliment_planning = AlimentPlanning(
                                        repas_planning_id=repas_planning_id,
                                        aliment_id=aliment_id,
                                        quantite=quantite,
                                        calories=(aliment.calories * quantite) / 100
                                    )
                                    db.session.add(nouveau_aliment_planning)
                                    db.session.delete(aliment_planning)
                            else:
                                # Mettre à jour la quantité
                                aliment = Aliment.query.get(aliment_id)
                                aliment_planning.quantite = quantite
                                aliment_planning.calories = (aliment.calories * quantite) / 100
                    else:
                        # Ajouter un nouvel aliment
                        aliment = Aliment.query.get(aliment_id)
                        if aliment:
                            nouvel_aliment = AlimentPlanning(
                                repas_planning_id=repas_planning_id,
                                aliment_id=aliment_id,
                                quantite=quantite,
                                calories=(aliment.calories * quantite) / 100
                            )
                            db.session.add(nouvel_aliment)
            
            # Recalculer le total des calories du repas
            aliments_maj = AlimentPlanning.query.filter_by(repas_planning_id=repas_planning_id).all()
            total_calories = sum(a.calories for a in aliments_maj)
            repas_planning.total_calories = total_calories
            
            # Recalculer le total des calories du jour
            jour.total_calories = sum(r.total_calories for r in jour.repas)
            
            db.session.commit()
            flash('Repas modifié avec succès!', 'success')
            return redirect(url_for('voir_planning', planning_id=planning_id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Erreur lors de la modification: {str(e)}', 'danger')
            print(f"Erreur détaillée: {e}")  # Pour le débogage
    
    return render_template('modifier_repas_planning.html',
                         planning=planning,
                         repas=repas_planning,
                         aliments_repas=aliments_repas,
                         aliments_disponibles=aliments_disponibles,
                         user=current_user)

@app.route('/planning/<int:planning_id>/ajouter-aliment-repas/<int:repas_planning_id>', methods=['POST'])
@login_required
def ajouter_aliment_repas_planning(planning_id, repas_planning_id):
    """Ajouter un aliment à un repas existant"""
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    planning = PlanningRepas.query.get_or_404(planning_id)
    
    if planning.utilisateur_id != current_user.id:
        return jsonify({'success': False, 'error': 'Accès non autorisé'}), 403
    
    repas_planning = RepasPlanning.query.get_or_404(repas_planning_id)
    
    # Vérifier que le repas appartient bien au planning
    jour = JourPlanning.query.get(repas_planning.jour_id)
    if jour.planning_id != planning_id:
        return jsonify({'success': False, 'error': 'Accès non autorisé'}), 403
    
    data = request.get_json()
    aliment_id = data.get('aliment_id')
    quantite = data.get('quantite')
    
    if not aliment_id or not quantite:
        return jsonify({'success': False, 'error': 'Données manquantes'}), 400
    
    try:
        aliment = Aliment.query.get(aliment_id)
        if not aliment:
            return jsonify({'success': False, 'error': 'Aliment non trouvé'}), 404
        
        # Calculer les calories
        calories = (aliment.calories * quantite) / 100
        
        # Créer le nouvel aliment
        nouvel_aliment = AlimentPlanning(
            repas_planning_id=repas_planning_id,
            aliment_id=aliment_id,
            quantite=quantite,
            calories=calories
        )
        db.session.add(nouvel_aliment)
        db.session.flush()
        
        # Mettre à jour les totaux
        repas_planning.total_calories += calories
        jour.total_calories += calories
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'aliment': {
                'id': nouvel_aliment.idaliment_planning,
                'nom': aliment.nom,
                'quantite': quantite,
                'calories': calories
            }
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/planning/<int:planning_id>/supprimer-aliment/<int:aliment_planning_id>', methods=['POST'])
@login_required
def supprimer_aliment_planning(planning_id, aliment_planning_id):
    """Supprimer un aliment d'un repas"""
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    planning = PlanningRepas.query.get_or_404(planning_id)
    
    if planning.utilisateur_id != current_user.id:
        return jsonify({'success': False, 'error': 'Accès non autorisé'}), 403
    
    aliment_planning = AlimentPlanning.query.get_or_404(aliment_planning_id)
    repas_planning = RepasPlanning.query.get(aliment_planning.repas_planning_id)
    jour = JourPlanning.query.get(repas_planning.jour_id)
    
    if jour.planning_id != planning_id:
        return jsonify({'success': False, 'error': 'Accès non autorisé'}), 403
    
    try:
        # Sauvegarder les calories avant suppression
        calories_supprimees = aliment_planning.calories
        
        # Supprimer l'aliment
        db.session.delete(aliment_planning)
        
        # Mettre à jour les totaux
        repas_planning.total_calories -= calories_supprimees
        jour.total_calories -= calories_supprimees
        
        db.session.commit()
        
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

# Tableau de bord
@app.route('/dashboard')
@login_required
def dashboard():
    # Vérifier si le profil est complet
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    # Récupérer le dernier poids
    dernier_poids = obtenir_dernier_poids(current_user.id)
    if not dernier_poids:
        dernier_poids = current_user.poids_actuelle
    
    # Calculer l'âge
    age = calculer_age(current_user.date_naissance)
    
    # Utiliser l'objectif calorique stocké
    objectif_calorique = current_user.objectif_calorique
    
    # Si non défini, le calculer et le sauvegarder
    if not objectif_calorique:
        objectif_calorique = calculer_objectif_calorique(current_user)
        if objectif_calorique:
            current_user.objectif_calorique = objectif_calorique
            db.session.commit()
    
    # Récupérer les dernières activités
    activites_recentes = ActivitePhysique.query.filter_by(utilisateur_id=current_user.id)\
                                               .order_by(ActivitePhysique.date_activite.desc())\
                                               .limit(3)\
                                               .all()
    
    # Récupérer les derniers repas
    repas_recents = Repas.query.filter_by(utilisateur_id=current_user.id)\
                                .order_by(Repas.date_repas.desc())\
                                .limit(3)\
                                .all()
    
    # Calculer les totaux du jour
    aujourdhui = date.today()
    calories_repas_aujourdhui = 0
    calories_activites_aujourdhui = 0
    
    # Repas du jour
    repas_du_jour = Repas.query.filter_by(utilisateur_id=current_user.id)\
                              .filter(db.func.date(Repas.date_repas) == aujourdhui)\
                              .all()
    for repas in repas_du_jour:
        calories_repas_aujourdhui += (repas.total_calories or 0)
    
    # Activités du jour
    activites_du_jour = ActivitePhysique.query.filter_by(utilisateur_id=current_user.id)\
                                             .filter(db.func.date(ActivitePhysique.date_activite) == aujourdhui)\
                                             .all()
    for activite in activites_du_jour:
        calories_activites_aujourdhui += activite.calories_brulees
    
    # Calculer le solde calorique
    solde_calorique = 0
    if objectif_calorique:
        solde_calorique = calories_repas_aujourdhui - objectif_calorique - calories_activites_aujourdhui
    
    # Calculer le BMR et TDEE pour affichage
    bmr = calculer_bmr(current_user)
    tdee = calculer_tdee(current_user)
    
    return render_template('dashboard.html', 
                         user=current_user, 
                         age=age,
                         activites_recentes=activites_recentes,
                         repas_recents=repas_recents,
                         objectif_calorique=objectif_calorique,
                         bmr=bmr,
                         tdee=tdee,
                         totaux_jour={
                             'calories_consommees': calories_repas_aujourdhui,
                             'calories_brulees': calories_activites_aujourdhui
                         },
                         solde_calorique=solde_calorique,
                         dernier_poids=dernier_poids)

# Route pour afficher les détails de calcul des calories
@app.route('/details-calories')
@login_required
def details_calories():
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    bmr = calculer_bmr(current_user)
    tdee = calculer_tdee(current_user)
    objectif_calorique = current_user.objectif_calorique
    if not objectif_calorique:
        objectif_calorique = calculer_objectif_calorique(current_user)
    
    return render_template('details_calories.html',
                         user=current_user,
                         bmr=bmr,
                         tdee=tdee,
                         objectif_calorique=objectif_calorique)

# Route de déconnexion
@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Déconnexion réussie', 'info')
    return redirect(url_for('login'))

# Page d'accueil principale
@app.route('/')
def index():
    return redirect(url_for('login'))

# Affichage des routes pour débogage
@app.route('/routes')
def show_routes():
    routes = []
    for rule in app.url_map.iter_rules():
        routes.append({
            'endpoint': rule.endpoint,
            'methods': list(rule.methods),
            'path': rule.rule
        })
    return jsonify(routes)

@app.route('/scanner-qr')
@login_required
def scanner_qr():
    """Page du scanner QR code"""
    if not current_user.profil_complet:
        return redirect(url_for('completer_profil'))
    
    return render_template('scanner_qr.html', 
                         user=current_user,
                         today=date.today().strftime('%Y-%m-%d'))

@app.route('/rechercher-aliment-code', methods=['GET'])
@login_required
def rechercher_aliment_code():
    """Rechercher un aliment par code-barres (QR code) avec OpenFoodFacts"""
    code = request.args.get('code', '').strip()
    
    if not code:
        return jsonify({'success': False, 'message': 'Code vide'})
    
    # 1. D'abord chercher dans la base locale
    aliment_local = Aliment.query.filter(
        (Aliment.code_barres == code)
    ).first()
    
    if aliment_local:
        # Vérifier les préférences de l'utilisateur
        preference = PreferenceAliment.query.filter_by(
            utilisateur_id=current_user.id,
            idaliment=aliment_local.idaliment,
            categorie='exclu'
        ).first()
        
        if preference:
            return jsonify({
                'success': False, 
                'message': 'Cet aliment est dans votre liste d\'exclus',
                'code': 'excluded'
            })
        
        return jsonify({
            'success': True,
            'source': 'local',
            'aliment': {
                'id': aliment_local.idaliment,
                'nom': aliment_local.nom,
                'calories': aliment_local.calories,
                'proteines': aliment_local.proteines,
                'glucides': aliment_local.glucides,
                'lipides': aliment_local.lipides,
                'image_url': aliment_local.image_url,
                'marque': aliment_local.marque,
                'code_barres': aliment_local.code_barres
            }
        })
    
    # 2. Si pas trouvé localement, chercher sur OpenFoodFacts
    try:
        # L'API OpenFoodFacts utilise les codes-barres EAN-13
        response = requests.get(
            f'https://world.openfoodfacts.org/api/v0/product/{code}.json',
            timeout=5
        )
        
        if response.status_code == 200:
            data = response.json()
            
            if data.get('status') == 1:  # Produit trouvé
                product = data.get('product', {})
                
                # Extraire les nutriments pour 100g
                nutriments = product.get('nutriments', {})
                
                # Valeurs par défaut si non disponibles
                calories = nutriments.get('energy-kcal_100g') or nutriments.get('energy_100g', 0)
                if calories and isinstance(calories, str):
                    calories = float(calories) if calories.replace('.', '').isdigit() else 0
                
                proteines = nutriments.get('proteins_100g', 0)
                glucides = nutriments.get('carbohydrates_100g', 0)
                lipides = nutriments.get('fat_100g', 0)
                
                # Gérer le cas où les valeurs sont des chaînes
                try:
                    proteines = float(proteines) if proteines else 0
                except:
                    proteines = 0
                    
                try:
                    glucides = float(glucides) if glucides else 0
                except:
                    glucides = 0
                    
                try:
                    lipides = float(lipides) if lipides else 0
                except:
                    lipides = 0
                
                # Créer un dictionnaire avec les informations du produit
                aliment_info = {
                    'nom': product.get('product_name', 'Nom inconnu'),
                    'calories': float(calories) if calories else 0,
                    'proteines': proteines,
                    'glucides': glucides,
                    'lipides': lipides,
                    'image_url': product.get('image_url', product.get('image_front_url', '')),
                    'marque': product.get('brands', 'Marque inconnue'),
                    'quantite_package': product.get('quantity', ''),
                    'code_barres': code,
                    'ingredients': product.get('ingredients_text_fr', product.get('ingredients_text', '')),
                    'labels': product.get('labels', ''),
                    'categories': product.get('categories', '')
                }
                
                return jsonify({
                    'success': True,
                    'source': 'openfoodfacts',
                    'aliment': aliment_info
                })
        
        # Produit non trouvé
        return jsonify({
            'success': False,
            'message': 'Produit non trouvé dans OpenFoodFacts',
            'code': 'not_found'
        })
        
    except requests.exceptions.Timeout:
        return jsonify({
            'success': False,
            'message': 'Timeout lors de la recherche sur OpenFoodFacts',
            'code': 'timeout'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Erreur de recherche: {str(e)}',
            'code': 'error'
        })

@app.route('/ajouter-aliment-depuis-api', methods=['POST'])
@login_required
def ajouter_aliment_depuis_api():
    """Ajouter un aliment trouvé via API à la base locale"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'message': 'Données manquantes'})
        
        code_barres = data.get('code_barres')
        
        # Vérifier si l'aliment existe déjà
        existing = Aliment.query.filter_by(code_barres=code_barres).first()
        if existing:
            return jsonify({
                'success': False, 
                'message': 'Cet aliment existe déjà dans la base',
                'aliment_id': existing.idaliment
            })
        
        # Créer le nouvel aliment
        nouvel_aliment = Aliment(
            nom=data['nom'],
            calories=data['calories'],
            proteines=data['proteines'],
            glucides=data['glucides'],
            lipides=data['lipides'],
            code_barres=code_barres,
            image_url=data.get('image_url', ''),
            marque=data.get('marque', ''),
            quantite_package=data.get('quantite_package', ''),
            source='openfoodfacts'
        )
        
        db.session.add(nouvel_aliment)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Aliment "{data["nom"]}" ajouté avec succès!',
            'aliment_id': nouvel_aliment.idaliment
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/ajouter-repas-rapide', methods=['POST'])
@login_required
def ajouter_repas_rapide():
    """Ajouter rapidement un aliment à un repas après scan"""
    try:
        data = request.get_json()
        
        aliment_id = data.get('aliment_id')
        quantite = float(data.get('quantite', 100))
        type_repas = data.get('type_repas')
        date_repas_str = data.get('date_repas')
        
        if not all([aliment_id, type_repas, date_repas_str]):
            return jsonify({'success': False, 'message': 'Données manquantes'})
        
        # Convertir la date
        date_repas = datetime.strptime(date_repas_str, '%Y-%m-%d').date()
        date_repas_complete = datetime.combine(date_repas, datetime.now().time())
        
        # Récupérer l'aliment
        aliment = Aliment.query.get(aliment_id)
        if not aliment:
            return jsonify({'success': False, 'message': 'Aliment non trouvé'})
        
        # Vérifier les préférences
        preference = PreferenceAliment.query.filter_by(
            utilisateur_id=current_user.id,
            idaliment=aliment_id,
            categorie='exclu'
        ).first()
        
        if preference:
            return jsonify({'success': False, 'message': 'Cet aliment est exclu'})
        
        # Calculer les calories
        calories_aliment = (aliment.calories * quantite) / 100
        
        # Créer le repas
        nouveau_repas = Repas(
            type_repas=type_repas,
            date_repas=date_repas_complete,
            total_calories=calories_aliment,
            utilisateur_id=current_user.id
        )
        
        db.session.add(nouveau_repas)
        db.session.flush()
        
        # Ajouter l'aliment au repas
        repas_aliment = RepasAliment(
            idrepas=nouveau_repas.idrepas,
            idaliment=aliment_id,
            quantite=quantite
        )
        
        db.session.add(repas_aliment)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Aliment ajouté au repas avec succès',
            'repas_id': nouveau_repas.idrepas
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/scans-recents', methods=['GET'])
@login_required
def scans_recents():
    """Récupérer les aliments récemment scannés ou utilisés"""
    from sqlalchemy import func
    
    # Récupérer les aliments les plus utilisés par l'utilisateur
    aliments_utilises = db.session.query(
        Aliment.idaliment,
        Aliment.nom,
        Aliment.calories,
        Aliment.image_url,
        Aliment.marque,
        func.count(RepasAliment.idaliment).label('nb_utilisations')
    ).outerjoin(RepasAliment, Aliment.idaliment == RepasAliment.idaliment)\
     .outerjoin(Repas, RepasAliment.idrepas == Repas.idrepas)\
     .filter((Repas.utilisateur_id == current_user.id) | (Repas.utilisateur_id == None))\
     .group_by(Aliment.idaliment)\
     .order_by(func.count(RepasAliment.idaliment).desc())\
     .limit(15)\
     .all()
    
    result = []
    for aliment in aliments_utilises:
        result.append({
            'id': aliment.idaliment,
            'nom': aliment.nom,
            'calories': aliment.calories,
            'image_url': aliment.image_url,
            'marque': aliment.marque,
            'utilisations': aliment.nb_utilisations or 0
        })
    
    return jsonify(result)

@app.route('/aliment/<int:aliment_id>', methods=['GET'])
@login_required
def get_aliment(aliment_id):
    """Récupérer les détails d'un aliment"""
    aliment = Aliment.query.get(aliment_id)
    
    if aliment:
        return jsonify({
            'success': True,
            'aliment': {
                'id': aliment.idaliment,
                'nom': aliment.nom,
                'calories': aliment.calories,
                'proteines': aliment.proteines,
                'glucides': aliment.glucides,
                'lipides': aliment.lipides,
                'image_url': aliment.image_url,
                'marque': aliment.marque
            }
        })
    
    return jsonify({'success': False, 'message': 'Aliment non trouvé'})

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)