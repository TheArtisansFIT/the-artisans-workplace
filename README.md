# the-artisans-workplace

Backend URL: https://splitnest-1pic.onrender.com
Fronend URL: https://splitnest-frontend-six.vercel.app/
 > (alt): https://vercel.com/pestiveinvasions-projects/splitnest-frontend/G3N6tVLopM6QRu6MuFsHhTamLQ9u

## Static analysis (PA5 §2.4)

Run the same checks as CI from the repository root:

```sh
python -m pip install -r src/backend/requirements-dev.txt
python -m ruff check src/backend src/database
npm --prefix src/frontend ci
npm --prefix src/frontend run lint
```

Use Python 3.12 and a current Node.js 22 release to match CI. Ruff checks for
issues such as undefined names, unused imports, mutable argument defaults, and
late-bound loop variables. ESLint checks JavaScript and JSX for undefined names,
unreachable code, duplicate object keys, and React Hook order and dependencies.
