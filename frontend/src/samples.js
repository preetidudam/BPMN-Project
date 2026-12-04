export const PROCESS_SAMPLES = [
  {
    id: 'leave_request',
    title: 'Employee Leave Request',
    category: 'HR / Approval',
    badgeColor: 'emerald',
    text: 'An employee submits a leave request. The manager reviews the request. If approved, HR processes the leave. If rejected, the employee is notified and the process ends.',
    description: 'Classic conditional approval workflow with manager decision and HR execution.'
  },
  {
    id: 'order_fulfillment',
    title: 'E-Commerce Order Fulfillment',
    category: 'Supply Chain',
    badgeColor: 'blue',
    text: 'A customer places an order on the web portal. The system validates the payment. Then warehouse staff packs the goods while the logistics team arranges carrier pickup concurrently. Once both packing and pickup scheduling are complete, the carrier delivers the package to the customer and the order is marked completed.',
    description: 'Parallel split & join workflow involving automated systems, warehouse, and logistics.'
  },
  {
    id: 'loan_application',
    title: 'Mortgage Loan Application',
    category: 'Fintech / Banking',
    badgeColor: 'amber',
    text: 'An applicant submits a mortgage application. The loan officer checks the credit rating. If the credit score exceeds 700, the risk team assesses property collateral and the underwriting team approves the loan. If the credit score is 700 or below, the loan officer rejects the application and sends a denial notice to the applicant.',
    description: 'Financial risk assessment with exclusive conditional routing.'
  },
  {
    id: 'it_incident',
    title: 'IT Incident Resolution',
    category: 'IT Operations',
    badgeColor: 'purple',
    text: 'A user logs a critical service outage ticket. Tier 1 Support investigates the issue. If it is a known issue, Tier 1 applies standard remediation. If it is an unknown issue, Tier 1 escalates to the DevOps engineering team. The DevOps team fixes the bug, verifies service restoration, and closes the ticket.',
    description: 'Multi-tier technical escalation and resolution workflow.'
  }
];
