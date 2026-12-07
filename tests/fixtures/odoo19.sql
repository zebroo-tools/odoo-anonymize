-- Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
-- Minimal Odoo-19-like schema with test data. Only the tables and columns the
-- tests need; all values are invented.

CREATE TABLE ir_module_module (id serial PRIMARY KEY, name varchar NOT NULL, state varchar, latest_version varchar);
INSERT INTO ir_module_module (name, state, latest_version) VALUES
  ('base', 'installed', '19.0.1.3'), ('mail', 'installed', '19.0.1.0'), ('payment', 'installed', '19.0.2.0');

CREATE TABLE ir_model_data (id serial PRIMARY KEY, module varchar, name varchar, model varchar, res_id int);
CREATE TABLE ir_config_parameter (id serial PRIMARY KEY, key varchar NOT NULL UNIQUE, value text NOT NULL);
INSERT INTO ir_config_parameter (key, value) VALUES ('web.base.url', 'https://erp.kunde-ag.de');

CREATE TABLE res_partner (
  id serial PRIMARY KEY, name varchar, complete_name varchar, company_name varchar,
  commercial_company_name varchar, commercial_partner_id int, parent_id int,
  is_company boolean DEFAULT false, type varchar DEFAULT 'contact',
  email varchar, email_normalized varchar, phone varchar, mobile varchar, phone_sanitized varchar,
  street varchar, street2 varchar, zip varchar, city varchar, vat varchar, ref varchar,
  company_registry varchar, website varchar, comment text, signup_type varchar
);
CREATE TABLE res_company (id serial PRIMARY KEY, name varchar NOT NULL, partner_id int, email varchar);

INSERT INTO res_partner (id, name, complete_name, is_company, commercial_partner_id, email, phone, street, zip, city, vat) VALUES
  (1, 'Meine Firma GmbH', 'Meine Firma GmbH', true, 1, 'info@meinefirma.de', '+49 89 111111', 'Hauptstr. 1', '80331', 'München', 'DE111111111'),
  (2, 'Kunde AG', 'Kunde AG', true, 2, 'kontakt@kunde-ag.de', '+49 30 2222222', 'Industrieweg 7', '10115', 'Berlin', 'DE222222222');
INSERT INTO res_partner (id, name, complete_name, parent_id, commercial_partner_id, commercial_company_name, type,
                         email, email_normalized, phone, mobile, phone_sanitized, street, street2, zip, city, comment) VALUES
  (3, 'Erika Mustermann', 'Kunde AG, Erika Mustermann', 2, 2, 'Kunde AG', 'contact',
   'Erika Mustermann <erika@kunde-ag.de>', 'erika@kunde-ag.de', '+49 171 1234567', '+49 171 7654321', '+491711234567',
   'Gartenweg 3', 'Hinterhaus', '10117', 'Berlin', 'mag keine Anrufe'),
  (4, NULL, 'Kunde AG, Invoice', 2, 2, 'Kunde AG', 'invoice', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
INSERT INTO res_partner (id, name, complete_name, commercial_partner_id, email, email_normalized) VALUES
  (5, 'Erika M.', 'Erika M.', 5, 'erika@kunde-ag.de', 'erika@kunde-ag.de'),
  (6, 'Mitchell Admin', 'Mitchell Admin', 6, 'admin@meinefirma.de', 'admin@meinefirma.de');
SELECT setval('res_partner_id_seq', 10);
INSERT INTO res_company (id, name, partner_id, email) VALUES (1, 'Meine Firma GmbH', 1, 'info@meinefirma.de');

CREATE TABLE res_users (
  id serial PRIMARY KEY, login varchar NOT NULL UNIQUE, password varchar, partner_id int,
  signature text, totp_secret varchar, active boolean DEFAULT true
);
INSERT INTO res_users (id, login, password, partner_id, signature, totp_secret) VALUES
  (1, '__system__', NULL, 1, NULL, NULL),
  (2, 'admin', '$pbkdf2-sha512$x', 6, '<p>Mitchell</p>', NULL),
  (7, 'erika@kunde-ag.de', '$pbkdf2-sha512$y', 3, '<p>Gruß Erika</p>', 'JBSWY3DPEHPK3PXP');
CREATE TABLE res_users_apikeys (id serial PRIMARY KEY, user_id int, key varchar);
INSERT INTO res_users_apikeys (user_id, key) VALUES (7, 'hash');

CREATE TABLE res_partner_bank (
  id serial PRIMARY KEY, partner_id int, acc_number varchar NOT NULL, sanitized_acc_number varchar, acc_holder_name varchar
);
INSERT INTO res_partner_bank (partner_id, acc_number, sanitized_acc_number, acc_holder_name) VALUES
  (1, 'DE89 3704 0044 0532 0130 00', 'DE89370400440532013000', NULL),
  (3, 'DE44 5001 0517 5407 3249 31', 'DE44500105175407324931', 'Erika Mustermann');

CREATE TABLE resource_resource (id serial PRIMARY KEY, name varchar, resource_type varchar);
INSERT INTO resource_resource (id, name, resource_type) VALUES (1, 'Erika Mustermann', 'user'), (2, 'Beamer', 'material');
CREATE TABLE hr_employee (
  id serial PRIMARY KEY, name varchar, resource_id int, work_email varchar, private_email varchar,
  private_phone varchar, birthday date, place_of_birth varchar, emergency_contact varchar
);
INSERT INTO hr_employee (name, resource_id, work_email, private_email, private_phone, birthday, place_of_birth, emergency_contact) VALUES
  ('Erika Mustermann', 1, 'erika.mustermann@meinefirma.de', 'erika.privat@web.de', '+49 160 9998887', '1985-06-15', 'Köln', 'Hans Mustermann');
CREATE TABLE hr_version (
  id serial PRIMARY KEY, employee_id int, private_street varchar, private_street2 varchar, private_zip varchar,
  private_city varchar, identification_id varchar, ssnid varchar, children int, wage numeric
);
INSERT INTO hr_version (employee_id, private_street, private_zip, private_city, identification_id, ssnid, children, wage) VALUES
  (1, 'Rosenweg 12', '50667', 'Köln', 'L01X00T47', '12150685M123', 2, 5123.45);

CREATE TABLE account_move (
  id serial PRIMARY KEY, partner_id int, invoice_partner_display_name varchar, invoice_source_email varchar
);
INSERT INTO account_move (partner_id, invoice_partner_display_name, invoice_source_email) VALUES
  (3, 'Kunde AG, Erika Mustermann', NULL), (NULL, '@From: rechnung@lieferant.de', 'rechnung@lieferant.de');

CREATE TABLE mail_message (
  id serial PRIMARY KEY, model varchar, res_id int, body text, subject varchar, record_name varchar,
  email_from varchar, reply_to varchar, message_id varchar
);
INSERT INTO mail_message (model, res_id, body, subject, record_name, email_from, message_id) VALUES
  ('res.partner', 3, '<p>Hallo Erika, bitte an erika@kunde-ag.de antworten.</p>', 'Angebot', 'Erika Mustermann',
   'Erika Mustermann <erika@kunde-ag.de>', '<abc@kunde-ag.de>'),
  ('res.partner', 2, NULL, NULL, 'Kunde AG', NULL, NULL);
CREATE TABLE mail_mail (id serial PRIMARY KEY, mail_message_id int, body_html text, email_to text);
INSERT INTO mail_mail (mail_message_id, body_html, email_to) VALUES (1, '<p>Hallo</p>', 'erika@kunde-ag.de');
CREATE TABLE mail_tracking_value (id serial PRIMARY KEY, mail_message_id int, old_value_char varchar, new_value_char varchar);
INSERT INTO mail_tracking_value (mail_message_id, old_value_char, new_value_char) VALUES (1, 'alt@kunde-ag.de', 'erika@kunde-ag.de');
CREATE TABLE mail_activity (id serial PRIMARY KEY, summary varchar, note text);
INSERT INTO mail_activity (summary, note) VALUES ('Erika anrufen', '<p>Tel. +49 171 1234567</p>');

CREATE TABLE discuss_channel (id serial PRIMARY KEY, name varchar NOT NULL, channel_type varchar, description text);
INSERT INTO discuss_channel (name, channel_type, description) VALUES
  ('Erika Mustermann, Mitchell Admin', 'chat', NULL), ('general', 'channel', 'Allgemein');

CREATE TABLE ir_attachment (
  id serial PRIMARY KEY, name varchar NOT NULL, res_model varchar, res_field varchar, res_id int,
  type varchar NOT NULL DEFAULT 'binary', url varchar, public boolean DEFAULT false,
  store_fname varchar, db_datas bytea, checksum varchar, file_size int, mimetype varchar,
  index_content text, description text
);

CREATE TABLE ir_cron (id serial PRIMARY KEY, name varchar, active boolean);
INSERT INTO ir_cron (id, name, active) VALUES (1, 'Autovacuum', true), (2, 'Mails senden', true);
INSERT INTO ir_model_data (module, name, model, res_id) VALUES ('base', 'autovacuum_job', 'ir.cron', 1);
CREATE TABLE ir_mail_server (
  id serial PRIMARY KEY, name varchar NOT NULL, smtp_host varchar, smtp_port int, smtp_encryption varchar,
  smtp_authentication varchar, smtp_user varchar, smtp_pass varchar, active boolean DEFAULT true
);
INSERT INTO ir_mail_server (name, smtp_host, smtp_port, smtp_encryption, smtp_authentication, smtp_user, smtp_pass)
  VALUES ('Produktiv', 'smtp.kunde-ag.de', 587, 'starttls', 'login', 'erp@kunde-ag.de', 'geheim');
CREATE TABLE fetchmail_server (id serial PRIMARY KEY, name varchar, active boolean, "user" varchar, password varchar);
INSERT INTO fetchmail_server (name, active, "user", password) VALUES ('Eingang', true, 'erp@kunde-ag.de', 'geheim');
CREATE TABLE payment_provider (id serial PRIMARY KEY, name varchar, state varchar);
INSERT INTO payment_provider (name, state) VALUES ('Stripe', 'enabled'), ('Demo', 'test');
CREATE TABLE ir_act_server (id serial PRIMARY KEY, state varchar, webhook_url varchar);
INSERT INTO ir_act_server (state, webhook_url) VALUES ('webhook', 'https://hooks.kunde-ag.de/x'), ('code', NULL);

CREATE TABLE product_template (id serial PRIMARY KEY, name jsonb);
INSERT INTO product_template (name) VALUES ('{"en_US": "Chair", "de_DE": "Stuhl"}');
CREATE TABLE sale_order (id serial PRIMARY KEY, partner_id int, note text);
INSERT INTO sale_order (partner_id, note) VALUES (3, '<p>Zahlbar in 14 Tagen</p>');

-- Stored copies and leftovers that keep contact data outside the main fields.
INSERT INTO res_partner (id, name, complete_name, commercial_partner_id, email, email_normalized) VALUES
  (8, 'Mark Brown', 'Mark Brown', 8, 'mark.brown23@example.com', 'mark.brown23@example.com');
CREATE TABLE crm_lead (
  id serial PRIMARY KEY, contact_name varchar, email_from varchar, email_normalized varchar,
  email_domain_criterion varchar
);
INSERT INTO crm_lead (contact_name, email_from, email_normalized, email_domain_criterion) VALUES
  ('Erika Mustermann', 'erika@kunde-ag.de', 'erika@kunde-ag.de', '@kunde-ag.de'),
  ('Max Muster', 'Max Muster <max.muster@gmail.com>', 'max.muster@gmail.com', 'max.muster@gmail.com'),
  (NULL, NULL, NULL, NULL);
CREATE TABLE mail_compose_message (id serial PRIMARY KEY, email_from varchar, body text);
INSERT INTO mail_compose_message (email_from, body) VALUES
  ('Erika Mustermann <erika@kunde-ag.de>', '<p>Hallo Erika</p>');
CREATE TABLE project_task (id serial PRIMARY KEY, name varchar NOT NULL, partner_phone varchar);
INSERT INTO project_task (name, partner_phone) VALUES ('Einrichtung', '+49 171 1234567'), ('Intern', NULL);
-- Shipped Odoo templates quote placeholder addresses that demo partners also use.
CREATE TABLE mail_template (id serial PRIMARY KEY, body_html jsonb, mail_server_id int);
INSERT INTO mail_template (body_html) VALUES
  ('{"en_US": "<p>Dear Mark Brown (mark.brown23@example.com), welcome!</p>"}');
