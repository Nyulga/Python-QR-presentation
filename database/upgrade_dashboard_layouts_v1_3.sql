CREATE TABLE IF NOT EXISTS user_dashboard_layouts (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id INT UNSIGNED NOT NULL,
  page_name VARCHAR(80) NOT NULL,
  layout_json TEXT NOT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_user_dashboard_layouts_user_page (user_id, page_name),
  KEY idx_user_dashboard_layouts_user_id (user_id),
  CONSTRAINT fk_user_dashboard_layouts_user_id
    FOREIGN KEY (user_id) REFERENCES users(id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
