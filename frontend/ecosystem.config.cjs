module.exports = {
  apps: [
    {
      name: "dashboard-front",
      cwd: "/home/moetaz/apps/dashboard/frontend",
      script: "npm",
      args: "start -- --port 3002",
      instances: 1,
      exec_mode: "fork",
      env: {
        NODE_ENV: "production",
        PORT: "3002",
      },
    },
  ],
};
