const fs = require('node:fs/promises');
const path = require('node:path');
const { randomUUID } = require('node:crypto');

const [directory, id] = process.argv.slice(2);
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;

async function request(action, value) {
    if (typeof value !== 'string') throw new TypeError('동작에는 문자열이 필요합니다.');
    const job = path.join(directory, `request-${randomUUID()}.job`);
    await fs.writeFile(`${job}.tmp`, `${id}\n${action}\n${value}`);
    await fs.rename(`${job}.tmp`, job);
    try {
        for (let attempt = 0; attempt < 280; attempt++) {
            try {
                const result = await fs.readFile(`${job}.result`, 'utf8');
                if (result !== 'ok') throw new Error(result);
                return;
            } catch (error) {
                if (error.code !== 'ENOENT') throw error;
            }
            await new Promise(resolve => setTimeout(resolve, 50));
        }
        throw new Error('단축키 엔진이 응답하지 않습니다.');
    } finally {
        await Promise.all([job, `${job}.result`].map(file => fs.unlink(file).catch(() => {})));
    }
}

const shortcut = Object.freeze({
    run: name => request('run', name),
    open: value => {
        const url = new URL(value);
        if (!['http:', 'https:'].includes(url.protocol) || /["\r\n]/.test(url.href)) {
            throw new TypeError('http 또는 https 주소를 입력하세요.');
        }
        return request('open', url.href);
    },
    notify: message => request('notify', message),
});

async function main() {
    try {
        const code = await fs.readFile(path.join(directory, `${id}.js`), 'utf8');
        await new AsyncFunction('shortcut', code)(shortcut);
    } catch (error) {
        const message = String(error.message).replace(/[\r\n]/g, ' ');
        if (id === 'validate') {
            process.stderr.write(message);
            process.exitCode = 1;
        } else {
            await fs.appendFile(path.join(directory, 'errors.log'), `${id}: ${message}\n`).catch(() => {});
        }
    }
}

if (id === 'validate') {
    fs.readFile(directory, 'utf8').then(code => new AsyncFunction('shortcut', code)).catch(error => {
        process.stderr.write(error.message);
        process.exitCode = 1;
    });
} else {
    setTimeout(() => process.exit(1), 16000).unref();
    void main();
}
