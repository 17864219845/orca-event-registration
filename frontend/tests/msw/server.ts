import { setupServer } from 'msw/node'

/** 全局 MSW server；各用例通过 server.use() 追加 handler。 */
export const server = setupServer()
