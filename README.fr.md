# elec-fr-platform

[English](README.md) · **Français**

Une plateforme de données qui prévoit la consommation d'électricité en France pour le lendemain. Chaque jour, elle collecte des données publiques, les transforme dans BigQuery, prévoit chaque heure du lendemain et publie un tableau de bord en ligne. Elle coûte 0 €.

[![CI](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/workflows/ci.yml)
[![Pipeline quotidien](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/workflows/daily.yml/badge.svg)](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/workflows/daily.yml)

> **Tableau de bord en ligne :** [elec-fr-platform.streamlit.app](https://elec-fr-platform.streamlit.app/?lang=fr). Après 12 heures sans visite, il se met en veille : un bouton permet de le réveiller.

<img src="docs/images/dashboard.jpg" alt="Le tableau de bord : prévision pour le lendemain, avec le pic, la moyenne et l'écart avec la semaine précédente" width="620">

*La page existe aussi en français.*

## Fonctionnement

```mermaid
flowchart TB
    S1[éco2mix, RTE<br>consommation et production] --> ING
    S2[Open-Meteo<br>prévisions de température] --> ING
    subgraph DAG["DAG Airflow, exécuté chaque jour par GitHub Actions"]
        ING[Ingestion<br>Python] --> DBT[Modèles et tests<br>dbt] --> ML[Prévision<br>scikit-learn] --> PUB[Publication]
    end
    ING --> BQ[(Sandbox BigQuery)]
    DBT <--> BQ
    BQ --> ML
    PUB --> GIT[(Branche data sur GitHub<br>Parquet et CSV)]
    GIT --> APP[Tableau de bord Streamlit]
```

- **Ingestion.** Chaque mois est téléchargé, contrôlé, puis remplacé en entier : on peut relancer le pipeline sans risque.
- **Transformation.** dbt construit une table horaire de la consommation et une table quotidienne de la production, changements d'heure compris.
- **Prévision.** Une régression ridge par heure de la journée, réentraînée chaque jour. Elle n'utilise que ce qui était connu à minuit, la veille du jour prévu.
- **Publication.** Les données n'arrivent sur la branche publique `data` que si toutes les étapes précédentes ont réussi.

## Résultats

Erreur moyenne des prévisions horaires. Le modèle a été choisi sur 2025 ; 2026 a été gardée pour le test final.

| Du 1er janvier au 28 décembre 2026 | MAE | MAPE |
|---|---|---|
| Même heure, semaine précédente (référence) | 3 375 MW | 6,38 % |
| Prévision de RTE pour le lendemain, telle que publiée | 1 316 MW | 2,61 % |
| **Ce modèle** | **941 MW** | **1,84 %** |
| Prévision de RTE pour le lendemain, décalage habituel retiré | 769 MW | 1,50 % |

**Le modèle divise par 3,6 l'erreur de la référence, mais il ne bat pas vraiment RTE**, le gestionnaire du réseau de transport d'électricité. La prévision publiée par RTE est en moyenne inférieure d'environ 1 GW à la consommation consolidée, c'est-à-dire corrigée et publiée plus tard. Sans ce décalage, RTE est devant. Sur les données en temps réel de novembre et décembre, RTE est aussi devant, sans aucune correction : 887 MW contre 1 242 MW.

Ces chiffres viennent d'une simulation jour par jour de l'année 2026. Les prévisions en conditions réelles commencent avec le 30 décembre 2026. [Méthode et résultats détaillés](docs/reports/phase-4-forecast.md) (en anglais).

## Choix techniques

| Besoin | Choix | Raison |
|---|---|---|
| Entrepôt de données | Sandbox BigQuery | Un vrai entrepôt cloud, gratuit et sans carte bancaire |
| Transformation | dbt | SQL, tests et documentation au même endroit |
| Orchestration | Airflow, exécuté par GitHub Actions | Ordre des tâches, nouvelles tentatives et durées maximales, sans payer de serveur |
| Stockage permanent | Parquet sur une branche Git | Gratuit et public ; les tables de la sandbox BigQuery expirent après 60 jours |
| Prévision | Régression ridge (scikit-learn) | Explicable, et meilleure que des arbres boostés sur 2025 |
| Tableau de bord | Streamlit | Uniquement du Python ; lit des fichiers publics, donc aucun secret |
| Infrastructure | Terraform | Les ressources cloud sont décrites dans le code ; GitHub se connecte sans clé stockée |

## Lancer le projet

Le tableau de bord ne demande que Python 3.12 (commandes PowerShell) :

```powershell
git clone https://github.com/Ghaith-Saidani/elec-fr-platform.git
cd elec-fr-platform
py -3.12 -m venv .dashboard-venv
.dashboard-venv\Scripts\pip install -r dashboard\requirements.txt
.dashboard-venv\Scripts\streamlit run dashboard\app.py
```

Pour lancer les tests ou tout le pipeline, avec votre propre projet Google Cloud, suivez [le guide d'installation](docs/running.md) (en anglais).

## Tests et CI

Chaque pull request lance, en parallèle :

- l'analyse du code Python et SQL (linting), et la validation de Terraform ;
- 127 tests Python, sur l'ingestion, la prévision, le tableau de bord et le DAG. Certains vérifient que le modèle ne voit jamais le futur ;
- 34 tests de données et 7 tests unitaires dbt, changements d'heure compris, sur les deux derniers mois de données réelles ;
- 4 tests des limites de BigQuery, sur la vraie sandbox.

## Limites

- **Trois exécutions planifiées de suite ne sont pas encore prouvées.** La première a réussi le 29 décembre 2026. La deuxième a échoué : GitHub l'a lancée avec 8 heures de retard, après minuit, ce qui a révélé une erreur de date. [L'incident et sa correction (en anglais)](docs/reports/phase-3-orchestration.md#incident-of-30-december-2026).
- **Le planificateur de GitHub ne garantit rien** : une exécution peut démarrer en retard ou être annulée. La suivante rattrape les données, mais une prévision manquée reste manquante, comme celle du 31 décembre 2026.
- **Les jours froids sont le point faible du modèle.** Son erreur monte à 1 774 MW quand la température moyenne est inférieure à 5 °C.
- **Moins de trois ans d'historique**, et une prévision sans intervalle d'incertitude.

## Coût : 0 €

Aucun compte de facturation n'est lié au projet. Voici les limites gratuites qui ont guidé sa conception :

| Service | Limite | Réponse |
|---|---|---|
| Sandbox BigQuery | 10 Gio de stockage à vie | Une construction dbt complète écrit 2,48 Mo. Tous usages confondus : environ 15 % du quota par an (estimation) |
| Sandbox BigQuery | Les tables expirent après 60 jours | Reconstruites avant l'échéance à partir de l'archive Parquet |
| Sandbox BigQuery | Pas de `MERGE` ni de `DELETE` | Les mois sont remplacés en entier |
| GitHub Actions | La planification s'arrête après 60 jours sans activité sur le dépôt | Réactivée à la main |

## En savoir plus

Ces documents sont en anglais.

- [Site de documentation dbt](https://ghaith-saidani.github.io/elec-fr-platform/) : tables, colonnes, tests et dépendances
- [Plan, avancement et décisions de conception](docs/plan.md)
- [Guide d'installation](docs/running.md)
- Rapports de phase : [0, fondations](docs/reports/phase-0-foundations.md) · [1, ingestion](docs/reports/phase-1-ingestion.md) · [2, dbt](docs/reports/phase-2-dbt.md) · [3, orchestration](docs/reports/phase-3-orchestration.md) · [4, prévision](docs/reports/phase-4-forecast.md) · [5, tableau de bord](docs/reports/phase-5-dashboard.md) · [6, README et audit](docs/reports/phase-6-readme.md)

## Données et licences

- Électricité : éco2mix, RTE, publié par [ODRÉ](https://odre.opendatasoft.com/), [Licence Ouverte 2.0](https://www.data.gouv.fr/pages/legal/licences/etalab-2-0).
- Météo : [Open-Meteo.com](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Son API gratuite est réservée à un usage non commercial.
- Les données sont transformées : moyennes horaires et quotidiennes, et température nationale.
- Code : [MIT](LICENSE).
