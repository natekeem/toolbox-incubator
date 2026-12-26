import React from 'react';

export default function SegmentedSwitch({ label, items, value, onChange }) {
  return <div className="sm-segment-switch" role="group" aria-label={label}
    style={{ '--sm-segment-count': items.length, '--sm-segment-index': items.findIndex(item => item.value === value) }}>
    <span className="sm-segment-thumb" aria-hidden="true" />
    {items.map(item => <button key={item.value} type="button" data-testid={item.testId}
      aria-pressed={item.value === value} onClick={() => onChange(item.value)}>{item.label}</button>)}
  </div>;
}
