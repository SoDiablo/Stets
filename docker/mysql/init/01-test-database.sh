#!/bin/bash
# Runs once, on the first start of an empty MySQL volume.
# Creates the test database used by pytest and grants it to the application user.
#
# The official entrypoint may source this file (Linux/macOS) or execute it (Windows bind mounts
# look executable), so it uses the mysql client directly instead of entrypoint helper functions.
# No `set` options: when sourced they would change the entrypoint's own shell.

mysql --protocol=socket -uroot -p"${MYSQL_ROOT_PASSWORD}" <<EOSQL
CREATE DATABASE IF NOT EXISTS \`${DB_TEST_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_turkish_ci;
GRANT ALL PRIVILEGES ON \`${DB_TEST_NAME}\`.* TO '${MYSQL_USER}'@'%';
FLUSH PRIVILEGES;
EOSQL
