#!/usr/bin/env node

/**
 * Helper script to setup TimescaleDB
 * Runs: psql -U postgres -d solar_db -f prisma/timescaledb-setup.sql
 */

const { execSync } = require('child_process');
const path = require('path');

const psqlPath = 'C:\\Program Files\\PostgreSQL\\18\\bin\\psql.exe';
const setupFile = path.join(__dirname, 'prisma', 'timescaledb-setup.sql');

const command = `"${psqlPath}" -U postgres -d solar_db -f "${setupFile}"`;

console.log('Running TimescaleDB setup...');
console.log(`Command: ${command}\n`);

try {
  // Set password in environment to avoid interactive prompt
  const env = { ...process.env, PGPASSWORD: 'postgres' };
  
  execSync(command, { 
    stdio: 'inherit',
    env: env
  });
  console.log('\n✓ TimescaleDB setup completed successfully!');
} catch (error) {
  console.error('\n✗ TimescaleDB setup failed!');
  console.error(`Error: ${error.message}`);
  process.exit(1);
}
