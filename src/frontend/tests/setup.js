// jsdom does not provide TextEncoder/TextDecoder by default, which
// react-router-dom's development build requires.
const { TextEncoder, TextDecoder } = require('util')
global.TextEncoder = TextEncoder
global.TextDecoder = TextDecoder
globalThis.IS_REACT_ACT_ENVIRONMENT = true
