-- =============================================================================
-- ResumeIQ Normalized MySQL 8.0 Schema (v2 — Full Suite)
-- Character Set: utf8mb4 / Collation: utf8mb4_unicode_ci / Engine: InnoDB
-- =============================================================================

CREATE DATABASE IF NOT EXISTS resumeiq
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE resumeiq;

CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(120) NOT NULL,
  email VARCHAR(255) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  target_role VARCHAR(120) NULL,
  headline VARCHAR(200) NULL,
  is_active_account TINYINT(1) NOT NULL DEFAULT 1,
  email_verified TINYINT(1) NOT NULL DEFAULT 0,
  email_verified_at DATETIME NULL,
  last_login_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_users_email (email),
  KEY ix_users_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS user_custom_skills (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  skill_name VARCHAR(100) NOT NULL,
  category VARCHAR(64) NOT NULL,
  aliases_json JSON NOT NULL,
  pack_name VARCHAR(64) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_user_custom_skills_user_skill (user_id, skill_name),
  KEY ix_user_custom_skills_user_id (user_id),
  KEY ix_user_custom_skills_category (category),
  KEY ix_user_custom_skills_pack_name (pack_name),
  CONSTRAINT fk_user_custom_skills_user
    FOREIGN KEY (user_id) REFERENCES users (id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS resumes (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  original_filename VARCHAR(255) NOT NULL,
  stored_filename VARCHAR(128) NOT NULL,
  file_extension VARCHAR(10) NOT NULL,
  mime_type VARCHAR(100) NOT NULL,
  file_size_bytes INT NOT NULL,
  file_sha256 CHAR(64) NOT NULL,
  page_count INT NOT NULL DEFAULT 0,
  word_count INT NOT NULL DEFAULT 0,
  parse_status VARCHAR(32) NOT NULL DEFAULT 'parsed',
  parse_warning TEXT NULL,
  extracted_text LONGTEXT NOT NULL,
  parsed_metadata_json JSON NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_resumes_stored_filename (stored_filename),
  KEY ix_resumes_user_id (user_id),
  KEY ix_resumes_file_sha256 (file_sha256),
  KEY ix_resumes_parse_status (parse_status),
  KEY ix_resumes_created_at (created_at),
  KEY ix_resumes_user_created (user_id, created_at),
  CONSTRAINT fk_resumes_user
    FOREIGN KEY (user_id) REFERENCES users (id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS extracted_skills (
  id INT AUTO_INCREMENT PRIMARY KEY,
  resume_id INT NOT NULL,
  skill_name VARCHAR(100) NOT NULL,
  category VARCHAR(64) NOT NULL,
  matched_alias VARCHAR(100) NULL,
  frequency INT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_extracted_skills_resume_skill (resume_id, skill_name),
  KEY ix_extracted_skills_resume_id (resume_id),
  KEY ix_extracted_skills_category (category),
  CONSTRAINT fk_extracted_skills_resume
    FOREIGN KEY (resume_id) REFERENCES resumes (id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS analyses (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  resume_id INT NOT NULL,
  job_title VARCHAR(150) NULL,
  company_name VARCHAR(150) NULL,
  job_description LONGTEXT NOT NULL,
  application_status VARCHAR(24) NOT NULL DEFAULT 'saved',
  job_url VARCHAR(500) NULL,
  applied_at DATETIME NULL,
  follow_up_date DATE NULL,
  application_notes TEXT NULL,
  overall_score DOUBLE NOT NULL DEFAULT 0,
  skill_match_score DOUBLE NOT NULL DEFAULT 0,
  keyword_coverage_score DOUBLE NOT NULL DEFAULT 0,
  text_similarity_score DOUBLE NOT NULL DEFAULT 0,
  section_completeness_score DOUBLE NOT NULL DEFAULT 0,
  matched_skill_count INT NOT NULL DEFAULT 0,
  missing_skill_count INT NOT NULL DEFAULT 0,
  jd_skill_count INT NOT NULL DEFAULT 0,
  score_explanation_json JSON NOT NULL,
  keyword_analysis_json JSON NOT NULL,
  section_feedback_json JSON NOT NULL,
  suggestions_json JSON NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_analyses_user_id (user_id),
  KEY ix_analyses_resume_id (resume_id),
  KEY ix_analyses_created_at (created_at),
  KEY ix_analyses_application_status (application_status),
  KEY ix_analyses_user_created (user_id, created_at),
  KEY ix_analyses_user_status (user_id, application_status),
  CONSTRAINT fk_analyses_user
    FOREIGN KEY (user_id) REFERENCES users (id)
    ON DELETE CASCADE,
  CONSTRAINT fk_analyses_resume
    FOREIGN KEY (resume_id) REFERENCES resumes (id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS analysis_skills (
  id INT AUTO_INCREMENT PRIMARY KEY,
  analysis_id INT NOT NULL,
  skill_name VARCHAR(100) NOT NULL,
  category VARCHAR(64) NOT NULL,
  status VARCHAR(20) NOT NULL,
  in_resume TINYINT(1) NOT NULL DEFAULT 0,
  in_job_description TINYINT(1) NOT NULL DEFAULT 0,
  importance VARCHAR(20) NOT NULL DEFAULT 'standard',
  UNIQUE KEY uq_analysis_skills_analysis_skill (analysis_id, skill_name),
  KEY ix_analysis_skills_analysis_id (analysis_id),
  KEY ix_analysis_skills_category (category),
  KEY ix_analysis_skills_status (status),
  CONSTRAINT fk_analysis_skills_analysis
    FOREIGN KEY (analysis_id) REFERENCES analyses (id)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
