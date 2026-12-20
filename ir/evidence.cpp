#include <llvm/Config/llvm-config.h>
#include <llvm/IR/Attributes.h>
#include <llvm/IR/Module.h>
#include <llvm/Passes/PassBuilder.h>
#include <llvm/Passes/PassPlugin.h>
#include <llvm/Support/JSON.h>
#include <llvm/Support/raw_ostream.h>

namespace {
struct Evidence : llvm::PassInfoMixin<Evidence> {
    llvm::PreservedAnalyses run(llvm::Module& module, llvm::ModuleAnalysisManager&) {
        using Attr = llvm::Attribute;
        std::int64_t count = 0, required = 0, strong = 0, basic = 0, asan = 0, frames = 0;
        for (const auto& fn : module) {
            if (fn.isDeclaration() || fn.hasAvailableExternallyLinkage())
                continue;
            ++count;
            if (fn.hasFnAttribute(Attr::StackProtectReq))
                ++required;
            else if (fn.hasFnAttribute(Attr::StackProtectStrong))
                ++strong;
            else if (fn.hasFnAttribute(Attr::StackProtect))
                ++basic;
            if (fn.hasFnAttribute(Attr::SanitizeAddress))
                ++asan;
            if (fn.hasFnAttribute("frame-pointer") &&
                fn.getFnAttribute("frame-pointer").getValueAsString() == "all")
                ++frames;
        }
        llvm::json::Object report{{"schema", "binaryguard/ir/v1"}, {"llvm", LLVM_VERSION_MAJOR},
                                   {"definitions", count}, {"required", required}, {"strong", strong},
                                   {"basic", basic}, {"unspecified", count - required - strong - basic},
                                   {"address_sanitizer", asan}, {"frame_pointer_all", frames}};
        llvm::errs() << llvm::json::Value(std::move(report)) << '\n';
        return llvm::PreservedAnalyses::all();
    }
    static bool isRequired() { return true; }
};
} // namespace

extern "C" LLVM_ATTRIBUTE_WEAK llvm::PassPluginLibraryInfo llvmGetPassPluginInfo() {
    return {LLVM_PLUGIN_API_VERSION, "BinaryGuardEvidence", "1", [](llvm::PassBuilder& builder) {
        builder.registerPipelineParsingCallback(
            [](llvm::StringRef name, llvm::ModulePassManager& manager,
               llvm::ArrayRef<llvm::PassBuilder::PipelineElement> inner) {
                if (name != "binaryguard-evidence" || !inner.empty())
                    return false;
                manager.addPass(Evidence{});
                return true;
            });
    }};
}
