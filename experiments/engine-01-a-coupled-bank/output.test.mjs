// Isolated output checks. Only inert text in a new local scratch directory.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join} from 'node:path';
import test from 'node:test';
import {outputLocation,writeNew} from './local.mjs';

const bytes=Buffer.from('output check\n');
const sha=b=>createHash('sha256').update(b).digest('hex');
const digest=sha(bytes);

function scratch(t) {
  const dir=fs.mkdtempSync(join(fs.realpathSync(tmpdir()),'engine-output-'));
  const file=join(dir,'marker');
  t.after(()=>{
    if (fs.existsSync(file)) fs.unlinkSync(file);
    fs.rmdirSync(dir);  // A temporary file left behind also fails the test.
  });
  const handle=outputLocation(file);
  t.after(()=>handle.close());
  return {dir,file,handle};
}

test('private marker, exact readback, no overwrite or temporary names',t=>{
  const {dir,file,handle}=scratch(t);
  assert.equal(fs.statSync(dir).mode&0o7777,0o700);
  assert.throws(()=>writeNew(handle,bytes,'wrong'),/save-digest/);
  assert.deepEqual(fs.readdirSync(dir),[]);
  writeNew(handle,bytes,digest);
  const other=Buffer.from('second marker\n');
  assert.throws(()=>writeNew(handle,other,sha(other)),{code:'EEXIST'});
  assert.throws(()=>outputLocation(file),/output-exists/);
  assert.deepEqual(fs.readFileSync(file),bytes);
  const saved=fs.statSync(file);
  assert.equal(saved.uid,process.geteuid());
  assert.equal(saved.mode&0o7777,0o600);
  assert.equal(saved.nlink,1);
  assert.deepEqual(fs.readdirSync(dir),['marker']);
});

test('released directory handle is unusable',t=>{
  const {dir,handle}=scratch(t);
  handle.close();
  assert.throws(()=>writeNew(handle,bytes,digest),/output-closed/);
  assert.deepEqual(fs.readdirSync(dir),[]);
});

// Only inspection results are mocked. No directory or path is modified.
for (const [field,reason] of [
  ['dev',/output-directory-changed/],['ino',/output-directory-changed/],
  ['uid',/output-private/],['mode',/output-private/]
]) test('refuse changed directory '+field+' before creating a file',t=>{
  const {dir,handle}=scratch(t);
  const stat=fs.lstatSync;
  t.mock.method(fs,'lstatSync',(path,options)=>{
    const info=stat(path,options);
    if (path!==dir || !options?.bigint) return info;
    const value=field==='mode'?info.mode|0o020n:info[field]+1n;
    return Object.assign(Object.create(info),{[field]:value});
  });
  const opened=t.mock.method(fs,'openSync');
  assert.throws(()=>writeNew(handle,bytes,digest),reason);
  assert.equal(opened.mock.callCount(),0);
  assert.deepEqual(fs.readdirSync(dir),[]);
});

test('refuse an untrusted ancestor before creating a file',t=>{
  const {dir,handle}=scratch(t);
  const stat=fs.lstatSync;
  t.mock.method(fs,'lstatSync',(path,options)=>{
    const info=stat(path,options);
    if (path!==dirname(dir) || !options?.bigint) return info;
    return Object.assign(Object.create(info),{mode:(info.mode|0o022n)&~0o1000n});
  });
  const opened=t.mock.method(fs,'openSync');
  assert.throws(()=>writeNew(handle,bytes,digest),/output-parent/);
  assert.equal(opened.mock.callCount(),0);
  assert.deepEqual(fs.readdirSync(dir),[]);
});

for (const kind of ['gitfile','HEAD']) {
  test('repeat the checkout exclusion for '+kind,t=>{
    const {dir,handle}=scratch(t);
    const stat=fs.lstatSync,git=join(dirname(dir),'.git');
    t.mock.method(fs,'lstatSync',(path,options)=>{
      if (path===git) return {isDirectory:()=>kind==='HEAD'};
      if (path===join(git,'HEAD')) return {};
      return stat(path,options);
    });
    const opened=t.mock.method(fs,'openSync');
    assert.throws(()=>writeNew(handle,bytes,digest),/output-in-git/);
    assert.equal(opened.mock.callCount(),0);
    assert.deepEqual(fs.readdirSync(dir),[]);
  });
}

test('publication error cleans up the private marker',t=>{
  const {dir,handle}=scratch(t);
  t.mock.method(fs,'linkSync',()=>{throw Error('mock-link-error');});
  assert.throws(()=>writeNew(handle,bytes,digest),/mock-link-error/);
  assert.deepEqual(fs.readdirSync(dir),[]);
});

for (const [stage,at] of [['open',1],['write',2],['link',3]]) {
  test('path check denied before '+stage+' leaves scratch empty',t=>{
    const {dir,handle}=scratch(t);
    const resolve=fs.realpathSync;
    let checks=0;
    t.mock.method(fs,'realpathSync',path=>++checks===at?null:resolve(path));
    const open=t.mock.method(fs,'openSync'),write=t.mock.method(fs,'writeFileSync');
    const link=t.mock.method(fs,'linkSync');
    assert.throws(()=>writeNew(handle,bytes,digest),/output-path/);
    assert.equal(open.mock.callCount(),at>1?1:0);
    assert.equal(write.mock.callCount(),at>2?1:0);
    assert.equal(link.mock.callCount(),0);
    assert.deepEqual(fs.readdirSync(dir),[]);
  });
}
