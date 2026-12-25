import { useState } from 'react';
import type { TodayItem } from '../types';
import { fmtMoney } from '../lib/format';

interface Props {
  item: TodayItem;
  onConfirm: (itemId: number, amount: number) => void;
}

export default function AmountSheet({ item, onConfirm }: Props) {
  const [value, setValue] = useState(String(item.estimate));

  function confirm() {
    const v = Number(value);
    onConfirm(item.item_id, Number.isFinite(v) && v >= 0 ? v : 0);
  }

  return (
    <>
      <div className="sheet-grip" />
      <div className="sheet-scroll">
        <h2 className="sheet-title" style={{ fontSize: 18 }}>
          这次实际到手多少？
        </h2>
        <p className="sheet-sum">
          {item.title} · {item.app_name}。{item.reward_desc}。按实际填，账本才算得准。
        </p>
        <div className="amount-box">
          <span>¥</span>
          <input
            type="number"
            inputMode="decimal"
            step="0.01"
            min="0"
            value={value}
            aria-label="实际到手金额"
            onChange={(e) => setValue(e.target.value)}
          />
        </div>
        <div className="quick">
          <button type="button" onClick={() => setValue('0')}>
            没拿到，填 0
          </button>
          <button type="button" onClick={() => setValue(String(item.estimate))}>
            按估算 {fmtMoney(item.estimate)}
          </button>
        </div>
      </div>
      <div className="sheet-foot">
        <button type="button" className="btn block primary" onClick={confirm}>
          确认打卡
        </button>
      </div>
    </>
  );
}
