# Performance reviews and goals

## Workflow

Managers, Team Leads, HR Admins and Company Admins may create a review for an in-scope active employee. A review starts as a draft and is visible only to authorized management. Sharing publishes the review to that employee; the employee can acknowledge it. Acknowledgement records receipt, not agreement.

Review periods use inclusive start/end dates. One review is allowed per employee for the exact period. Ratings are optional and range from one to five. Summary, strengths and development areas are plain text; no preset HR rubric or legal entitlement is implied.

Goals can be created by HR/Admin for any active employee, by managers/team leads for their own profile or managed team, and by employees for themselves. Visible employees can update progress from zero to 100; reaching 100 marks a goal complete. Goals have a start date, due date and optional description.

## Access and privacy

- HR/Admin can see all organization reviews and goals.
- Managers/Team Leads can see their managed teams and their own goals. They can create and share reviews only for their managed teams.
- Employees can see their own goals and reviews only after they have been shared.
- Review narrative and goal descriptions are never copied to audit metadata. Audit records contain entity IDs, status, progress and employee IDs.
- API querysets and related employee selection enforce organization/team scope. The database enforces review period, rating, date and progress constraints.

## API and persistence

The domain is under `/performance/reviews/` and `/performance/goals/` organization routes. `performance.0001_initial` creates `PerformanceReview` and `PerformanceGoal`, with uniqueness for review periods and check constraints for ratings, dates and progress.
