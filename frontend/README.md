# Privacy-First RAG Gateway — React Frontend

A modern, attractive React frontend for the Privacy-First Secure RAG Gateway. Built with TypeScript, Tailwind CSS, and Vite for a smooth development experience.

## Features

✨ **Modern UI/UX**
- Clean, gradient-based design with glass morphism effects
- Responsive layout that works on all screen sizes
- Smooth animations and transitions
- Dark mode ready

🔐 **Security-Focused Interface**
- Real JWT-based authentication
- Secure token management
- Visual RBAC clearance indicators
- Audit log display for compliance

📊 **Rich Data Visualization**
- Query results with detailed pipeline traces
- Token vault browser with RBAC masking
- RBAC policy matrix
- Audit log with injection detection highlighting

🎯 **User Experience**
- Sample query templates for quick testing
- Real-time document upload
- Collapsible query details
- Color-coded status indicators

## Tech Stack

- **React 18** - UI framework
- **TypeScript** - Type safety
- **Tailwind CSS** - Styling
- **Vite** - Build tool
- **Axios** - HTTP client

## Getting Started

### Prerequisites

- Node.js 16+ and npm/yarn
- FastAPI backend running on `http://localhost:8000`

### Installation

```bash
cd frontend
npm install
```

### Development

```bash
npm run dev
```

The app will be available at `http://localhost:3000`

### Build

```bash
npm run build
```

### Environment Variables

Create a `.env` file in the frontend directory:

```
VITE_API_URL=http://localhost:8000
```

## Project Structure

```
frontend/
├── src/
│   ├── components/
│   │   ├── LoginPage.tsx        # Authentication page
│   │   ├── Dashboard.tsx        # Main navigation and layout
│   │   ├── QueryResultDisplay.tsx # Query results visualization
│   │   └── pages/
│   │       ├── QueryPage.tsx    # Secure query interface
│   │       ├── DocumentsPage.tsx # Knowledge base management
│   │       ├── VaultPage.tsx    # Token vault viewer
│   │       ├── RBACPage.tsx     # RBAC policy display
│   │       └── AuditPage.tsx    # Audit log viewer
│   ├── services/
│   │   └── api.ts              # API client
│   ├── types/
│   │   └── index.ts            # TypeScript type definitions
│   ├── App.tsx                 # Main app component
│   ├── main.tsx                # Entry point
│   └── index.css               # Global styles
├── index.html
├── package.json
├── tsconfig.json
├── tailwind.config.ts
├── vite.config.ts
└── postcss.config.js
```

## Key Components

### LoginPage
- Demo account quick-login buttons
- Manual login form
- Backend connectivity check

### Dashboard
- Navigation between pages
- User info display with clearance badge
- Logout functionality

### QueryPage
- Natural language query input
- Sample query templates
- Real-time query processing with loading states
- Detailed result visualization

### DocumentsPage
- Document upload interface
- Knowledge base browser
- Document metadata display

### VaultPage
- Token vault display
- RBAC-masked sensitive values
- Filter and search capabilities

### RBACPage
- Clearance level definitions
- Entity visibility matrix
- Folder RBAC policy display

### AuditPage
- Query history with timestamps
- Injection detection highlighting
- Expandable entry details

## API Integration

The frontend communicates with the FastAPI backend through the `APIClient` class in `services/api.ts`. All API calls include JWT bearer token authentication.

### Endpoints Used

- `POST /login` - User authentication
- `GET /auth/me` - Current user info
- `POST /query` - Execute secure query
- `GET /documents` - List documents
- `POST /ingest` - Upload document
- `GET /tokens` - Token vault
- `GET /rbac/policy` - RBAC configuration
- `GET /audit` - Audit log
- `GET /health` - Backend health check

## Styling

The frontend uses Tailwind CSS with a custom design system:

- **Colors**: Blue/purple gradient primary, slate grays for text
- **Components**: Glass morphism cards, gradient buttons, badges
- **Typography**: Inter font stack with responsive sizing
- **Animations**: Smooth transitions and loading spinners

### Reusable Classes

```css
.glass              /* Glass morphism card base */
.gradient-text      /* Blue-to-purple gradient text */
.btn-primary        /* Primary action button */
.btn-secondary      /* Secondary action button */
.btn-danger         /* Destructive action button */
.input-field        /* Styled form input */
.card               /* Standard card component */
.badge              /* Tag/badge element */
.badge-success      /* Success badge variant */
.badge-warning      /* Warning badge variant */
.badge-danger       /* Danger badge variant */
.badge-info         /* Info badge variant */
```

## Browser Support

- Chrome/Edge 90+
- Firefox 88+
- Safari 14+
- Mobile browsers (iOS Safari 14+, Android Chrome)

## Performance

- Vite for fast HMR during development
- Tree-shaking and code splitting in production
- Lazy-loaded page components
- Optimized bundle size (~250KB gzipped)

## Troubleshooting

### Backend connection fails
- Ensure FastAPI backend is running on `http://localhost:8000`
- Check `VITE_API_URL` environment variable
- Verify CORS is enabled on the backend

### Login fails
- Check demo account credentials in `LoginPage.tsx`
- Verify backend is serving auth endpoints

### Styles not applying
- Clear browser cache and rebuild: `npm run build`
- Check Tailwind config is correct

## Future Enhancements

- [ ] Dark mode toggle
- [ ] Export query results (PDF/JSON)
- [ ] Advanced filtering in token vault
- [ ] Custom theme support
- [ ] Accessibility improvements (WCAG 2.1 AA)
- [ ] Internationalization (i18n)
- [ ] Real-time collaboration features
- [ ] Query history management

## Contributing

When adding new components:
1. Use TypeScript for type safety
2. Follow the existing component structure
3. Use Tailwind classes for styling
4. Add JSDoc comments for props
5. Test across different screen sizes

## License

Same as parent project (Privacy-RAG)
