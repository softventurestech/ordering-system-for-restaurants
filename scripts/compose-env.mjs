import {randomBytes} from "node:crypto"
import {writeFileSync} from "node:fs"
const content=["OWNER_PASSWORD","RUNTIME_PASSWORD","SESSION_SECRET","MANAGER_PASSWORD"].map(name=>name+"="+randomBytes(32).toString("base64url")).join("\n")
writeFileSync(".env",content+"\nPUBLIC_BASE_URL=http://localhost:3000\n",{flag:"wx",mode:0o600})
console.log("Created .env with private development credentials. Staff username: manager.")
