// Puter.js bridge for Helium Code: one JSON request on stdin, NDJSON events on stdout.
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
// stdout carries the protocol, so anything the SDK logs goes to stderr.
console.log = console.info = console.debug = console.warn = (...args) => console.error(...args);

const emit = (event) => process.stdout.write(JSON.stringify(event) + '\n');
const finish = (code) => process.stdout.write('', () => process.exit(code));
// Never serialise an SDK error object: its request body carries the auth token and the prompt.
function describe(error) {
    const message = error?.error?.message ?? error?.message ?? (typeof error === 'string' ? error : null);
    const code = error?.error?.code ?? error?.code;
    if (typeof message === 'string' && message) return code ? `${message} (${code})` : message;
    if (error?.status === 0) return 'Could not reach Puter (network error).';
    return error?.status ? `Request failed (HTTP ${error.status}).` : 'Request failed.';
}

async function readRequest() {
    let raw = '';
    process.stdin.setEncoding('utf8');
    for await (const chunk of process.stdin) raw += chunk;
    return JSON.parse(raw);
}

try {
    const { init, getAuthToken } = require('@heyputer/puter.js/src/init.cjs');
    if (process.argv[2] === 'login') {
        emit({ type: 'token', token: await getAuthToken() });
    } else {
        const request = await readRequest();
        const puter = init(process.env.PUTER_AUTH_TOKEN);
        const response = await puter.ai.chat(request.messages, {
            model: request.model,
            reasoning_effort: request.reasoning_effort,
            max_tokens: request.max_tokens,
            stream: true,
        });
        for await (const part of response) {
            if (part.type === 'text') emit({ type: 'text', text: part.text });
            else if (part.type === 'usage') emit({ type: 'usage', details: part.usageDetails ?? null, raw: part.usage ?? null });
            else if (part.type === 'error') throw part;
            else emit({ type: 'ping' });
        }
        emit({ type: 'done' });
    }
    finish(0);
} catch (error) {
    emit({ type: 'error', message: describe(error) });
    finish(1);
}
