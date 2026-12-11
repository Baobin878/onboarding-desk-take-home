// Run the supplied CRM with three Case pages and three Task pages.
export default function build(b) {
  const sam = b.user({ name: 'Sam Reed', email: 'sam@example.test' });
  b.user({ name: 'Alex Lee', email: 'alex@example.test' });
  b.user({ name: 'Former Staff', email: 'former@example.test', active: false });
  const queue = b.queue();

  for (let i = 1; i <= 100; i++) {
    const account = b.account({ name: `Cafe ${i}` });
    b.case({ account, owner: i === 100 ? sam : queue, createdDaysAgo: i });
  }
  b.case({ account: b.account({ name: 'Closed' }), owner: sam, closed: true });

  const account = b.account({ name: 'Long history' });
  const deal = b.deal({ account, taxRate: 'sensitive-tax-text' });
  const kase = b.case({ account, deal, owner: queue, createdDaysAgo: 30 });
  b.task({ kase, subject: b.SUBJECTS.kickoff, status: 'Completed', createdDaysAgo: 20 });
  for (let i = 0; i < 200; i++) {
    b.task({ kase, subject: 'Note', status: 'Completed', createdDaysAgo: 10 });
  }
  b.task({ kase, subject: '  conduct kickoff meeting ', dueDate: b.chicagoDate(-2), createdDaysAgo: 1 });
  b.task({ kase, subject: b.SUBJECTS.kickoff, status: 'Canceled', createdDaysAgo: 0 });

  const broken = b.account({ name: 'Failed deal' });
  b.case({ account: broken, deal: b.deal({ account: broken, fault: 'read500' }), owner: queue });
  const timeout = b.case({ account: b.account({ name: 'Timed out' }), owner: queue });
  b.task({ kase: timeout, subject: b.SUBJECTS.equipment3pl, fault: 'write504' });
}
