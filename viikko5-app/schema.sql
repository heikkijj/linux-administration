CREATE DATABASE viikko5_chat CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
-- The application user is created on the server with a password from the
-- environment file; it only needs SELECT and INSERT:
-- CREATE USER 'viikko5_app'@'localhost' IDENTIFIED BY '<from /etc/viikko5/app.env>';
-- GRANT SELECT, INSERT ON viikko5_chat.* TO 'viikko5_app'@'localhost';
USE viikko5_chat;
CREATE TABLE messages (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  conversation_id CHAR(32) NOT NULL,
  role VARCHAR(16) NOT NULL,
  content TEXT NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_conversation (conversation_id, id)
);
