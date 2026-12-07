const readline = require('node:readline');

const token = process.env.KIMI_CODE_TOKEN;
const server = process.env.KIMI_CODE_WS_URL;
const subscriptions = new Set();
let socket;
let reconnectTimer;
let stopped = false;

function emit(value) {
  process.stdout.write(`${JSON.stringify(value)}\n`);
}

function send(value) {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(value));
}

function subscribe(sessionId) {
  subscriptions.add(sessionId);
  send({
    type: 'subscribe',
    request_id: `kanban-${Date.now()}-${Math.random().toString(16).slice(2)}`,
    session_id: sessionId,
    agent_ids: ['main'],
  });
}

function connect() {
  if (stopped) return;
  socket = new WebSocket(server, [`kimi-code.bearer.${token}`]);
  socket.onopen = () => {
    emit({ type: 'bridge.ready' });
    subscriptions.forEach(subscribe);
  };
  socket.onmessage = event => {
    try {
      emit(JSON.parse(event.data));
    } catch {
      emit({ type: 'bridge.warning', message: 'Non-JSON WebSocket event' });
    }
  };
  socket.onerror = () => emit({ type: 'bridge.warning', message: 'WebSocket error' });
  socket.onclose = () => {
    if (!stopped) reconnectTimer = setTimeout(connect, 1500);
  };
}

const input = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
input.on('line', line => {
  try {
    const command = JSON.parse(line);
    if (command.type === 'subscribe' && command.sessionId) subscribe(command.sessionId);
  } catch {
    emit({ type: 'bridge.warning', message: 'Invalid bridge command' });
  }
});
input.on('close', () => {
  stopped = true;
  clearTimeout(reconnectTimer);
  socket?.close();
  process.exit(0);
});

connect();
