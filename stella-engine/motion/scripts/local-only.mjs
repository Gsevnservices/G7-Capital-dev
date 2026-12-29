// Remotion's small web server normally accepts visitors from the whole Wi-Fi network. Shop photos are
// private, so this makes it listen on this computer only. Loaded through NODE_OPTIONS.
import net from 'node:net';

const listen = net.Server.prototype.listen;
net.Server.prototype.listen = function (...args) {
  const first = args[0];
  if (first && typeof first === 'object' && 'port' in first && !first.path) args[0] = {...first, host: '127.0.0.1'};
  else if (typeof first === 'number') {
    if (typeof args[1] === 'string') args[1] = '127.0.0.1';
    else args.splice(1, 0, '127.0.0.1');
  }
  return listen.apply(this, args);
};
