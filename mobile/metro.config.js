// The dev server also passes requests under /__ziqio on to Ziqio's Python backend on this
// computer (port 8787). That lets the phone reach it through the same address the app was loaded
// from, including a tunnel address when the phone is away from this Wi-Fi. The backend itself
// listens only on this computer.
const { getDefaultConfig } = require('expo/metro-config');
const http = require('http');

const PREFIX = '/__ziqio';
const PORT = 8787;
const config = getDefaultConfig(__dirname);
const inner = config.server?.enhanceMiddleware;

config.server = {
  ...config.server,
  enhanceMiddleware: (middleware, server) => {
    const next = inner ? inner(middleware, server) : middleware;
    return (req, res, done) => {
      if (!req.url.startsWith(PREFIX + '/')) return next(req, res, done);
      const upstream = http.request(
        { host: '127.0.0.1', port: PORT, method: req.method, path: req.url.slice(PREFIX.length), headers: { ...req.headers, host: '127.0.0.1:' + PORT } },
        (answer) => {
          res.writeHead(answer.statusCode, answer.headers);
          answer.pipe(res);
        },
      );
      upstream.on('error', () => {
        if (!res.headersSent) res.writeHead(502, { 'content-type': 'application/json' });
        res.end(JSON.stringify({ detail: 'Ziqio\'s backend is not running on the computer. Start it with run-backend.sh in the ziqio folder.' }));
      });
      res.on('close', () => upstream.destroy());
      req.pipe(upstream);
    };
  },
};

module.exports = config;
