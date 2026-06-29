-- Base SQL miroir APSYS QR v1.5.2.
-- A lancer en tant qu'administrateur MariaDB/MySQL sur le serveur cible.
-- Remplacer les valeurs entre chevrons avant execution.

CREATE DATABASE IF NOT EXISTS apsys_qr_mirror
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS '<mirror_user>'@'%'
  IDENTIFIED BY '<mirror_password>';

GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX
  ON apsys_qr_mirror.*
  TO '<mirror_user>'@'%';

FLUSH PRIVILEGES;

-- La synchronisation v1.5.2 ecrit uniquement dans mirror_public_product_sheets.
-- Les anciennes tables miroir larges sont seulement videes si elles existent.
