-- Structure de la base Cogniface (PostgreSQL).
-- psql -d cogniface -f sql/schema.sql

CREATE TABLE public.absences (
    id integer NOT NULL,
    personne_id integer NOT NULL,
    date_absence date NOT NULL,
    motif character varying(100),
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE SEQUENCE public.absences_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.absences_id_seq OWNED BY public.absences.id;

CREATE TABLE public.horaires (
    id integer NOT NULL,
    heure_debut time without time zone NOT NULL,
    marge_minutes integer DEFAULT 5,
    heure_fin time without time zone DEFAULT '17:00:00'::time without time zone NOT NULL
);

CREATE SEQUENCE public.horaires_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.horaires_id_seq OWNED BY public.horaires.id;

CREATE TABLE public.personnes (
    id integer NOT NULL,
    nom character varying(100) NOT NULL,
    prenom character varying(100) NOT NULL,
    matricule character varying(50) NOT NULL,
    actif boolean DEFAULT true,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    embedding_path character varying(255)
);

CREATE SEQUENCE public.personnes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.personnes_id_seq OWNED BY public.personnes.id;

CREATE TABLE public.presences (
    id integer NOT NULL,
    personne_id integer NOT NULL,
    date_presence date NOT NULL,
    heure_arrivee time without time zone,
    retard_minutes integer DEFAULT 0,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    heure_sortie time without time zone,
    statut_arrivee character varying(20),
    statut_sortie character varying(20)
);

CREATE SEQUENCE public.presences_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.presences_id_seq OWNED BY public.presences.id;

ALTER TABLE ONLY public.absences ALTER COLUMN id SET DEFAULT nextval('public.absences_id_seq'::regclass);

ALTER TABLE ONLY public.horaires ALTER COLUMN id SET DEFAULT nextval('public.horaires_id_seq'::regclass);

ALTER TABLE ONLY public.personnes ALTER COLUMN id SET DEFAULT nextval('public.personnes_id_seq'::regclass);

ALTER TABLE ONLY public.presences ALTER COLUMN id SET DEFAULT nextval('public.presences_id_seq'::regclass);

ALTER TABLE ONLY public.absences
    ADD CONSTRAINT absences_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.horaires
    ADD CONSTRAINT horaires_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.personnes
    ADD CONSTRAINT personnes_matricule_key UNIQUE (matricule);

ALTER TABLE ONLY public.personnes
    ADD CONSTRAINT personnes_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.presences
    ADD CONSTRAINT presences_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.absences
    ADD CONSTRAINT unique_absence_personne_date UNIQUE (personne_id, date_absence);

ALTER TABLE ONLY public.presences
    ADD CONSTRAINT unique_presence_personne_date UNIQUE (personne_id, date_presence);

ALTER TABLE ONLY public.absences
    ADD CONSTRAINT absences_personne_id_fkey FOREIGN KEY (personne_id) REFERENCES public.personnes(id);

ALTER TABLE ONLY public.presences
    ADD CONSTRAINT presences_personne_id_fkey FOREIGN KEY (personne_id) REFERENCES public.personnes(id);

-- Horaire par défaut : 09:00, 5 minutes de marge.
INSERT INTO public.horaires (heure_debut, marge_minutes) VALUES ('09:00', 5);
