import { useCallback, useEffect, useState } from 'react';

const FILTER = { vendorId: 0x0483, productId: 0x5750 };

export function useHid() {
  const [device, setDevice] = useState<HIDDevice | null>(null);
  const [error, setError] = useState('');

  const open = async (d?: HIDDevice) => {
    if (!d) {
      return;
    }
    if (!d.opened) {
      await d.open();
    }
    setDevice(d);
    setError('');
  };
  const fail = (e: unknown) => setError(String(e));

  useEffect(() => {
    const hid = navigator.hid;
    if (!hid) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setError('WebHID is missing. Use Chrome or Edge on localhost or HTTPS.');
      return;
    }
    const match = (d: HIDDevice) => d.vendorId === FILTER.vendorId && d.productId === FILTER.productId;
    const onConnect = (e: HIDConnectionEvent) => {
      if (match(e.device)) {
        open(e.device).catch(fail);
      }
    };
    const onDisconnect = (e: HIDConnectionEvent) => setDevice((d) => (d === e.device ? null : d));
    hid.addEventListener('connect', onConnect);
    hid.addEventListener('disconnect', onDisconnect);
    hid
      .getDevices()
      .then((list) => open(list.find(match)))
      .catch(fail);
    return () => {
      hid.removeEventListener('connect', onConnect);
      hid.removeEventListener('disconnect', onDisconnect);
    };
  }, []);

  const connect = () =>
    navigator.hid
      ?.requestDevice({ filters: [FILTER] })
      .then(([d]) => open(d))
      .catch(fail);

  const send = useCallback(
    async (id: number, data: number[], feature = false) => {
      if (!device) {
        return false;
      }
      try {
        const bytes = new Uint8Array(data);
        await (feature ? device.sendFeatureReport(id, bytes) : device.sendReport(id, bytes));
        return true;
      } catch (e) {
        fail(e);
        return false;
      }
    },
    [device]
  );

  return { device, error, connect, send };
}
